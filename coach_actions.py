"""Game-side plans are immutable, single-use and tied to the loaded save."""

from dataclasses import dataclass
import json
import time

from coach_bridge import encode, session, PREVIEWS, READS, local_json

SNAPSHOT = {"set_tactic": "get_tactics", "change_match": "get_live_match", "set_training": "get_training"}
LABEL = {
    "Mentality": "心态",
    "Defensive": "防守",
    "Cautious": "谨慎",
    "Balanced": "平衡",
    "Positive": "积极",
    "Attacking": "进攻",
    "VeryDefensive": "非常防守",
    "VeryAttacking": "全力进攻",
    "Substitution": "换人",
    "Planned": "待执行",
    "Unchanged": "无需改变",
    "Done": "已完成",
    "Failed": "失败",
    "Skipped": "跳过",
}


def show(x):
    return LABEL.get(str(x), str(x) if x is not None else "—")


def describe(data):
    lines = []
    for s in data.get("steps", []):
        lines.append(
            f"{show(s['status'])} · {show(s['action'])} {s.get('subject','')}\n"
            f"{show(s.get('from'))} → {show(s.get('to'))}" + ("\n" + s["detail"] if s.get("detail") else "")
        )

    def option(label, item):
        if item:
            state = {None: "待执行", True: "完成", False: "未完成"}[item.get("done")]
            lines.append(
                f"{state} · {label}\n{(item.get('from') or {}).get('name','—')} → {item['to']['name']}"
            )

    for p in data.get("players", []):
        option(p["name"] + " 训练重点", p.get("focus"))
        option(p["name"] + " 训练强度", p.get("intensity"))
    for s in data.get("sessions", []):
        option(f"{s['date']} 第 {s['slot']+1} 节", s)
    lines.extend(data.get("notes") or [])
    return "\n\n".join(lines).replace("\u200b", "")


def identity(game):
    status = game.call("get_status")
    if not status.get("isSaveLoaded") or status.get("isProcessing") or not status.get("club"):
        raise ValueError("请先载入生涯，等游戏处理完成。")
    save = session()
    if not save or not status.get("gameDate"):
        raise ValueError("无法核实存档，未提交。")
    return save, status["club"], status["gameDate"]


def match_view(d):
    if not d.get("opponent") or not d.get("clock"):
        raise ValueError("无法确认当前比赛。")
    core = {
        k: d.get(k)
        for k in (
            "date",
            "opponent",
            "competition",
            "period",
            "clock",
            "goalsFor",
            "goalsAgainst",
            "tactic",
            "bench",
            "bookings",
        )
    }
    core["players"] = [
        (p.get("playerId"), p.get("slot"), p.get("hasLeft"), p.get("redCard")) for p in d.get("players", [])
    ]
    return core


def snapshot(game, name):
    d = game.call(SNAPSHOT[name])
    if name == "change_match":
        return match_view(d)
    if name == "set_training":
        return [
            [
                (
                    p["playerId"],
                    p.get("intensity"),
                    p.get("focus"),
                    p.get("intensityLocked"),
                    p.get("focusLocked"),
                )
                for p in d["players"]
            ],
            d["weeks"],
        ]
    a = d["active"]
    return [
        [(s["slot"], s.get("name"), s["isActive"]) for s in d["slots"]],
        {k: v for k, v in a.items() if k != "lineup"},
        [
            (
                p.get("playerId"),
                *[
                    {k: v for k, v in p[phase].items() if k not in ("roleOptions", "rating")}
                    for phase in ("inPossession", "outOfPossession")
                ],
            )
            for p in a["lineup"]
        ],
    ]


@dataclass(frozen=True)
class Plan:
    name: str
    args: str
    context: tuple
    before: str
    dry: str
    expires: float

    def summary(self):
        d = json.loads(self.dry)
        text = f"{self.context[1]} · {self.context[2]}\n存档 {self.context[0]}\n\n"
        if self.name == "set_tactic":
            text += (
                f"将启用战术槽 {d['slot']}。首发由所有槽共享，改变风格或阵型可能重置指令、角色或位置。\n\n"
            )
        if self.name == "change_match":
            text += f"对阵 {d['opponent']} · {d['clock']}。请保持暂停。换人会在下次死球生效，无法撤回。\n\n"
        return text + describe(d) + "\n\n可能部分完成，失败不会自动回滚。"


def verify(game, name, args, result):
    if result.get("applied") is not True:
        return "未确认生效 · " + str(result.get("refused") or describe(result) or "请核对游戏")
    info = describe(result)
    data = game.call(SNAPSHOT[name])
    ok = []
    if name == "set_training":
        players = {p["playerId"]: p for p in data["players"]}
        slots = {
            (day["date"], s["slot"]): s["type"]
            for w in data["weeks"]
            for day in w["days"]
            for s in day["sessions"]
        }
        for player in result.get("players", []):
            for k in ("focus", "intensity"):
                change = player.get(k)
                if change:
                    live = players.get(player["playerId"], {}).get(k) or {}
                    ok.append(change.get("done") is True and live.get("id") == change["to"]["id"])
        for s in result.get("sessions", []):
            ok.append(s.get("done") is True and slots.get((s["date"], s["slot"])) == s["to"]["id"])
    else:
        ok.extend(s["status"] in ("Done", "Unchanged") for s in result["steps"])
        live = name == "change_match"
        tactic = (data.get("tactic") if live else data["active"]) or {}
        if not live:
            ok.append(any(s["isActive"] and s["slot"] == args["slot"] for s in data["slots"]))
            if args.get("style"):
                ok.append(tactic.get("styleKey") == args["style"])
            for phase, shape in (args.get("formation") or {}).items():
                if shape:
                    ok.append(tactic.get(phase + "FormationKey") == shape)
        if args.get("mentality"):
            ok.append(tactic.get("mentality" if live else "mentalityKey") == args["mentality"])
        for key, value in (args.get("teamInstructions") or {}).items():
            ok.append((tactic.get("teamInstructions") or {}).get(key) == value)
        if args.get("substitutions"):
            on = {p.get("playerId") for p in data["players"] if not p.get("hasLeft")}
            for sub in args["substitutions"]:
                if sub["playerOn"] not in on or sub["playerOff"] in on:
                    info += "\n换人仍待死球或未完成，请看比赛画面。不要重复提交。"
                    ok.append(False)
        if args.get("bench") or args.get("lineup"):
            info += "\n首发与替补请结合游戏名单逐项确认。"
    return (
        ("游戏已返回完成结果，已回读状态。" if ok and all(ok) else "有步骤待核对或未完成，请勿重复提交。")
        + "\n"
        + info
    )


class Actions:
    def __init__(self, game):
        self.game = game
        self.pending = None

    def dispatch(self, name, args, allow, context):
        if name in READS:
            result = self.game.call(name, args)
            if name == "get_tactics":
                for p in result["active"]["lineup"]:
                    for phase in ("inPossession", "outOfPossession"):
                        p[phase].pop("roleOptions", None)
            return result
        if not allow or name not in PREVIEWS:
            raise ValueError("当前仅提供读取与建议。")
        if self.pending:
            raise ValueError("每轮只可预览一项方案，请先处理现有预览。")
        action = PREVIEWS[name]
        if not args or any(k.lower() in ("apply", "includehidden") for k in args):
            raise ValueError("只接受不含 apply 的预览参数。")
        if identity(self.game) != context:
            raise ValueError("存档或日期变化，请重新提问。")
        before = encode(snapshot(self.game, action))
        data = self.game.call(action, args)
        if data.get("applied") is not False:
            raise ValueError("未返回有效的预览。")
        if not (
            data.get("players")
            or data.get("sessions")
            or any(step["status"] == "Planned" for step in data.get("steps", []))
        ):
            return {"preview": data, "message": "无可提交的变更。"}
        self.pending = Plan(
            action,
            encode(args),
            context,
            before,
            encode(data),
            time.monotonic() + (90 if action == "change_match" else 240),
        )
        return {"preview": data, "message": "预览成功，需主教练在悬浮窗中手动确认。"}

    def execute(self, plan, ask):
        if not plan or self.pending is not plan:
            raise ValueError("方案已失效，请重新预览。")
        self.pending = None
        name, args = plan.name, json.loads(plan.args)
        if time.monotonic() > plan.expires or identity(self.game) != plan.context:
            raise ValueError("方案已过期或存档发生变化，请重新预览。")
        if encode(snapshot(self.game, name)) != plan.before:
            raise ValueError("游戏状态已变化，请重新预览。临场操作请先暂停比赛。")
        if encode(self.game.call(name, args)) != plan.dry or identity(self.game) != plan.context:
            raise ValueError("预览内容或生涯已改变，未执行。")
        if time.monotonic() > plan.expires:
            raise ValueError("预览超时，请重试。")

        def final_match_check(question):
            # The MCP server is blocked on elicitation. Recheck via the loopback
            # read endpoints, not via another call on its busy stdio stream.
            if not ask or not ask(question):
                return False
            try:
                if time.monotonic() > plan.expires or session() != plan.context[0]:
                    return False
                current = local_json("http://127.0.0.1:5120/api/v1/matches/live")
                return encode(match_view(current)) == plan.before and time.monotonic() <= plan.expires
            except Exception:
                return False

        try:
            result = self.game.call(name, args, commit=True, ask=final_match_check)
        except Exception as exc:
            return f"提交结果未知，请先核对游戏，不要重复操作。\n{exc}"
        if result.get("refused"):
            return "未执行。已取消、比赛状态变化或确认超时。"
        try:
            return verify(self.game, name, args, result)
        except Exception as exc:
            return f"已收到游戏响应，回读失败，请核对游戏。\n{describe(result)}\n{exc}"

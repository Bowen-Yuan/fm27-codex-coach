"""Terminal companion for inbox triage, match checkpoints and reviewed MCP actions."""

import argparse
import json
from pathlib import Path
import sys
import time

from coach_actions import Actions, identity
from coach_bridge import Game, READS, WRITES
from match_clock import GameButton, watch


def show(data):
    print(json.dumps(data, ensure_ascii=False, indent=2).replace("\u200b", ""), flush=True)


def important(msg):
    return bool(msg.get("isImportant") or msg.get("isPriority") or msg.get("mustReply"))


def inbox(game, unread):
    rows = {}
    skip = 0
    while True:
        page = game.call("get_inbox", dict(limit=100, skip=skip, unreadOnly=unread))
        batch = page["messages"]
        old = len(rows)
        rows.update((m["id"], m) for m in batch)
        skip += len(batch)
        if not batch or skip >= page["total"] or (unread and skip >= page["unread"]):
            break
        if len(rows) == old:
            raise RuntimeError("Inbox did not advance. Review the inbox manually.")
    return sorted(rows.values(), key=lambda m: not important(m))


def review_mail(game, args):
    context = identity(game)
    rows = inbox(game, True)
    for m in rows:
        if important(m) or args.all:
            show(m)
    print(f"{len(rows)} unread, {sum(map(important, rows))} flagged by FM.")
    if not rows or not args.mark_read:
        return
    if not args.all or any(m.get("mustReply") and not m.get("hasReplied") for m in rows):
        raise RuntimeError("Use --all and resolve mandatory replies before clearing the unread count.")
    button = GameButton("Mark all as read in the FM inbox")
    if context != identity(game) or rows != inbox(game, True):
        raise RuntimeError("Inbox changed. Review again.")
    button.click()
    time.sleep(0.7)
    print("Unread after click:", game.call("get_inbox", {"limit": 1})["unread"])


def yes(prompt):
    return sys.stdin.isatty() and input(f"{prompt}\nType YES to confirm: ") == "YES"


def send(game, name, args, apply=False):
    if name not in {"continue_game", "answer_message", "scout_player", "shortlist_player",
                    "search_database", "create_recruitment_focus", "scout_team", "set_set_pieces",
                    "run_player_search", "shortlist_players", "create_shortlist", "offer_trials",
                    "end_trials", "remove_recruitment_focus"}:
        raise ValueError("Unsupported operation")
    if any(k.lower() in {"apply", "includehidden"} for k in args):
        raise ValueError("Do not pass apply or includeHidden")
    if name == "search_database" and not apply:
        return {"preview": "Types this query into the in-game search box", "query": args.get("query")}
    params = dict(args)
    if name != "search_database":
        params["apply"] = apply

    def handle(msg):
        if "id" not in msg:
            return
        if msg.get("method") != "elicitation/create":
            game.pipe.send(id=msg["id"], error={"code": -32601, "message": "unsupported"})
            return
        accepted = apply and yes(msg["params"]["message"])
        game.pipe.send(id=msg["id"], result={"action": "accept" if accepted else "decline", "content": {}})

    result = game.pipe.request("tools/call", {"name": name, "arguments": params}, handle)
    raw = result["content"][0]["text"]
    if result.get("isError"):
        raise RuntimeError(raw[:500])
    data = json.loads(raw)
    if data.get("error") or data.get("refused"):
        raise RuntimeError(str(data)[:500])
    return data


def call(game, name, args, apply):
    if name in READS:
        if apply:
            raise ValueError("Read tools do not need --apply")
        return show(game.call(name, args))
    context = identity(game)
    if name in WRITES:
        actions = Actions(game)
        show(actions.dispatch("preview_" + name, args, True, context))
        if apply and actions.pending and yes(f"{context}: commit {name}?"):
            print(actions.execute(actions.pending, yes))
        return
    preview = send(game, name, args)
    show(preview)
    if not apply or (name == "answer_message" and "answer" not in args):
        return
    if name == "continue_game" and preview.get("next") not in ("OpenMessages", "Advance"):
        return
    if not yes(f"{context}: send {name}?"):
        return
    if identity(game) != context:
        raise RuntimeError("Save, club or date changed")
    if send(game, name, args) != preview:
        raise RuntimeError("The preview changed. Preview again.")
    show(send(game, name, args, True))
    if name == "continue_game":
        status = game.call("get_status")
        show(status)
        if not status.get("isProcessing"):
            for msg in inbox(game, True):
                if important(msg):
                    show(msg)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(required=True, dest="action")
    mail = sub.add_parser("inbox", help="Read unread messages, flagged first")
    mail.add_argument("--all", action="store_true", help="Include routine unread messages")
    mail.add_argument("--mark-read", action="store_true", help="Arm a single calibrated UI click")
    clock = sub.add_parser("watch", help="Watch one match checkpoint")
    clock.add_argument("minute", type=int, choices=(15, 30, 60, 75))
    clock.add_argument("--pause", action="store_true", help="Arm a single calibrated pause click")
    schema = sub.add_parser("schema")
    schema.add_argument("tool")
    cmd = sub.add_parser("call")
    cmd.add_argument("tool")
    cmd.add_argument("--params", type=Path, help="JSON object file, UTF-8")
    cmd.add_argument("--apply", action="store_true", help="Prompt for interactive confirmation")
    args = parser.parse_args()
    game = Game()
    try:
        game.connect()
        if args.action == "inbox":
            review_mail(game, args)
        elif args.action == "schema":
            show(game.tools[args.tool])
        elif args.action == "watch":
            identity(game)
            button = GameButton("Pause in a running match") if args.pause else None
            show(watch(args.minute, button))
            show(game.call("get_live_match"))
        else:
            params = json.loads(args.params.read_text("utf-8-sig")) if args.params else {}
            if not isinstance(params, dict):
                parser.error("Expected a JSON object")
            call(game, args.tool, params, args.apply)
    finally:
        game.close()


if __name__ == "__main__":
    main()

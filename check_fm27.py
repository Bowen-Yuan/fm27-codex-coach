"""Exercise the configured MCP transport without writing to FM or dumping player data."""
import json
import os
from pathlib import Path
import subprocess
import threading
import tomllib

ROOT = Path(__file__).resolve().parent
with (ROOT / ".codex/config.toml").open("rb") as f:
    config = tomllib.load(f)["mcp_servers"]["football-manager"]


def check(proc):
    def send(**data):
        proc.stdin.write(json.dumps({"jsonrpc": "2.0", **data}) + "\n")
        proc.stdin.flush()

    def request(number, method, **params):
        send(id=number, method=method, params=params)
        for line in proc.stdout:
            msg = json.loads(line)
            if msg.get("id") == number:
                if "error" in msg:
                    raise RuntimeError(msg["error"])
                return msg["result"]
        raise RuntimeError("MCP server closed the connection")

    def read(number, name):
        if name not in allowed:
            raise ValueError(name)
        result = request(number, "tools/call", name=name, arguments={})
        text = result["content"][0]["text"]
        if result.get("isError"):
            raise RuntimeError(text[:300])
        data = json.loads(text)
        if "error" in data:
            raise RuntimeError(f"{name}: {text[:300]}")
        return data

    hello = request(1, "initialize", protocolVersion="2025-06-18", capabilities={},
                    clientInfo={"name": "fm27-check", "version": "1.0"})
    send(method="notifications/initialized")
    available = {tool["name"] for tool in request(2, "tools/list")["tools"]}
    allowed = set(config["enabled_tools"])
    if not allowed or allowed - available or not all(t.startswith("get_") for t in allowed):
        raise RuntimeError(f"Check enabled_tools. Missing: {allowed - available}")
    print("MCP", hello["serverInfo"]["name"], hello["protocolVersion"],
          f"({len(allowed)} tools enabled in project, {len(available)} upstream)", flush=True)
    status = read(3, "get_status")
    print("FM27", status, flush=True)
    if not status.get("isSaveLoaded") or status.get("isProcessing"):
        print("Waiting for an open, idle career. Save-dependent checks skipped.")
        return
    squad = read(4, "get_squad")
    print(squad["teamName"], len(squad["players"]), "players", flush=True)
    tactics = read(5, "get_tactics")
    active = tactics["active"]
    print(len(tactics["slots"]), "slots, active:",
          [s["slot"] for s in tactics["slots"] if s["isActive"]],
          active.get("inPossessionFormation"), "/", active.get("outOfPossessionFormation"), flush=True)
    matches = read(6, "get_matches")
    print(len(matches["played"]), "matches played", len(matches["upcoming"]), "upcoming")
    if not squad["players"]:
        raise RuntimeError("No players returned")
    if not tactics["slots"]:
        print("No tactic slots yet. Open the tactics screen in the game.")


if __name__ == "__main__":
    with subprocess.Popen([config["command"], *config["args"]], cwd=config["cwd"],
                          env={**os.environ, **config["env"]}, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, text=True, encoding="utf-8") as process:
        timeout = threading.Timer(300, process.kill)
        timeout.start()
        try:
            check(process)
        finally:
            timeout.cancel()
            process.stdin.close()

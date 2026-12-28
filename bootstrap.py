"""Prepare the two local servers and generate a project-only Codex config."""

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tomllib

from fm27 import API, DOTNET, ENV, MCP, ROOT

SOURCE = "https://github.com/FootballManagerMCP/FootballManagerMCP.git"
PIN = "f88051c305be7d273cf180a111e1c36cb3e76126"
UPSTREAM = ROOT / "FootballManagerMCP"


def run(*command):
    subprocess.run(command, env=ENV, check=True, cwd=ROOT)


def checkout():
    if not UPSTREAM.exists():
        run("git", "init", UPSTREAM)
        run("git", "-C", UPSTREAM, "remote", "add", "origin", SOURCE)
    if not (UPSTREAM / ".git").is_dir():
        raise SystemExit(f"Expected a Git checkout at {UPSTREAM}")
    git = ["git", "-C", UPSTREAM]
    head = subprocess.run([*git, "rev-parse", "--verify", "--quiet", "HEAD"],
                          capture_output=True, text=True).stdout.strip()
    if not head:
        run(*git, "fetch", "--depth=1", SOURCE, PIN)
        run(*git, "checkout", "--detach", PIN)
    elif head != PIN:
        raise SystemExit(f"Expected upstream {PIN}, found {head}. Your checkout was left untouched.")
    if subprocess.check_output([*git, "status", "--porcelain"]).strip():
        raise SystemExit("Upstream has local changes. Build from a clean checkout.")


def configure():
    python = str(Path(sys.executable).resolve())
    tools = (ROOT / "tools.toml").read_text(encoding="utf8")
    if not all(t.startswith("get_") for t in tomllib.loads(tools)["enabled_tools"]):
        raise ValueError("Only read tools belong in tools.toml")

    def quote(val):
        return json.dumps(str(val), ensure_ascii=False)

    text = f"""[mcp_servers.football-manager]
command = {quote(python)}
args = ["-I", {quote(ROOT / "fm27.py")}]
cwd = {quote(ROOT)}
startup_timeout_sec = 35
tool_timeout_sec = 210
{tools.strip()}

[mcp_servers.football-manager.env]
MCPFM_WRITES = "off"
FM27_DOTNET = {quote(DOTNET)}
"""
    tomllib.loads(text)
    path = ROOT / ".codex/config.toml"
    path.parent.mkdir(exist_ok=True)
    if path.exists() and path.read_text("utf8") != text:
        alt = path.with_name("fm27.generated.toml")
        alt.write_text(text, encoding="utf8")
        raise SystemExit(f"Existing config differs. Merge {alt} into {path} manually.")
    path.write_text(text, encoding="utf8")
    print("Configured", path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game-dir", type=Path, help="Also deploy the plugin to this FM27 folder")
    parser.add_argument("--config-only", action="store_true", help="Reuse existing server builds")
    args = parser.parse_args()
    if args.config_only and args.game_dir:
        parser.error("--config-only cannot deploy a plugin")
    if not args.config_only:
        checkout()
        src = UPSTREAM / "src"
        for project, output in [(src / "McpServer", MCP), (src / "FootballManager/FootballManager.Api", API)]:
            run(DOTNET, "publish", project, "-c", "Release", "-o", output)
        if args.game_dir:
            game = args.game_dir.resolve(strict=True)
            if not (game / "fm.exe").is_file():
                raise SystemExit("Choose the game directory containing fm.exe")
            plugin = src / "Plugin/FootballManager.Plugin"
            run(DOTNET, "build", plugin, "-c", "Release", f"-p:FM27Dir={game}", "-p:SkipDeploy=true")
            target = game / "BepInEx/plugins/MCPFM"
            target.mkdir(exist_ok=True, parents=True)
            shutil.copy2(plugin / "bin/Release/net6.0/FootballManager.Plugin.dll", target)
            print("Installed plugin in", target)
    configure()


if __name__ == "__main__":
    main()

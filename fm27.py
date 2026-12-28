"""Codex stdio entry point. Start one local API and reuse it across MCP sessions."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import urllib.request

ROOT = Path(__file__).resolve().parent


def find_dotnet():
    local = ROOT / ".dotnet" / "dotnet.exe"
    candidate = os.getenv("FM27_DOTNET") or (local if local.is_file() else shutil.which("dotnet"))
    if not candidate or not Path(candidate).is_file():
        raise FileNotFoundError("Install the .NET 10 SDK or set FM27_DOTNET to dotnet.exe")
    return Path(candidate).resolve()


DOTNET = find_dotnet()
API = ROOT / "runtime" / "api"
MCP = ROOT / "runtime" / "mcp"
LOG = ROOT / "logs" / "api.log"
ENV = dict(os.environ, DOTNET_ROOT=str(DOTNET.parent), DOTNET_CLI_TELEMETRY_OPTOUT="1",
           NO_PROXY="localhost,127.0.0.1,::1", no_proxy="localhost,127.0.0.1,::1")
LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def healthy():
    try:
        with LOCAL.open("http://127.0.0.1:5120/health", timeout=1) as response:
            return response.read(64).strip() == b"Healthy"
    except OSError:
        return False


def start_api():
    if healthy():
        return
    LOG.parent.mkdir(exist_ok=True)
    with LOG.open("ab") as log:
        api = subprocess.Popen(
            [DOTNET, "FootballManager.Api.dll", "--urls", "http://localhost:5120"],
            cwd=API, env=dict(ENV, Serilog__MinimumLevel__Default="Warning"),
            creationflags=subprocess.CREATE_NO_WINDOW, stdin=subprocess.DEVNULL,
            stdout=log, stderr=subprocess.STDOUT,
        )
    for _ in range(80):
        time.sleep(0.2)
        if healthy():
            return
        if api.poll() is not None:
            # Another session may have won the race to bind port 5120.
            time.sleep(1)
            if healthy():
                return
            break
    raise RuntimeError(f"MCPFM API did not start. Check port 5120 and {LOG}")


if __name__ == "__main__":
    ENV["MCPFM_WRITES"] = "off"
    start_api()
    if sys.argv[1:] == ["--api"]:
        print("MCPFM API healthy on localhost:5120")
    else:
        # Inherit stdio unchanged. stdout belongs exclusively to MCP.
        server = subprocess.Popen([DOTNET, "McpServer.dll"], cwd=MCP, env=ENV)
        while True:
            try:
                sys.exit(server.wait(timeout=10))
            except subprocess.TimeoutExpired:
                # Windows can close the API along with the Codex session that
                # launched it. Recover while another session is still using it.
                if not healthy() and server.poll() is None:
                    start_api()

# FM27 Codex Coach

A Windows assistant for Football Manager 27. Ask Codex about your current save, review a proposed tactical change and confirm it from a small always-on-top window. A separate terminal client handles inbox triage, scouting, match checkpoints and CSV exports.

**The overlay and coaching prompts are in Simplified Chinese.** The terminal commands and this guide are in English. Player names and message bodies follow the game's language.

<p align="center"><img src="docs/overlay.png" width="350" alt="FM27 coach overlay showing a fictional team and a suggestion for playing through a high press"></p>
<p align="center"><em>Overlay preview with fictional match data and a sample conversation.</em></p>

## Choose an interface

| Interface | What it does | Who approves changes |
| --- | --- | --- |
| Codex project MCP | 30 read tools for the squad, match, tactics, training, inbox and finances | Read-only configuration |
| Desktop overlay | Advice, plus optional previews for team selection, tactics, training and live changes | You review the diff and confirm in the overlay |
| Terminal | Inspect tool schemas, triage mail, answer messages, scout, manage shortlists and advance one step | Interactive confirmation for each write |
| Match watch | Read one live checkpoint, with an optional click on the pause button | You position the pointer and arm one click |

[FootballManagerMCP](https://github.com/FootballManagerMCP/FootballManagerMCP) supplies the game plugin, local HTTP API and MCP server. This repository adds the Python clients, confirmation flow, setup script, match clock and reporting tools. The manager client uses the upstream MCP transport. The fast clock reads the plugin's local match record directly.

## Install on Windows

Use a separate test career for your first run. Back up the saves you care about before installing game plugins.

You need 64-bit Windows, an installed copy of FM27, Git, Python 3.11 or newer and the [.NET 10 SDK](https://dotnet.microsoft.com/download/dotnet/10.0). For the overlay, sign in to Codex and make sure its Windows CLI supports `codex app-server`. The terminal tools can run without Codex.

1. Follow [steps 1–3 of the pinned upstream guide](https://github.com/FootballManagerMCP/FootballManagerMCP/blob/f88051c305be7d273cf180a111e1c36cb3e76126/README.md) to install BepInEx 6 for Unity IL2CPP x64. Start FM once, let it generate the interop files and exit the game.
2. Open PowerShell. Replace the game path below with the folder containing `fm.exe`.

```powershell
git clone https://github.com/Bowen-Yuan/fm27-codex-coach.git
Set-Location fm27-codex-coach
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe bootstrap.py --game-dir "C:\Games\Football Manager 27"
```

The installer fetches the [pinned upstream revision](https://github.com/FootballManagerMCP/FootballManagerMCP/commit/f88051c305be7d273cf180a111e1c36cb3e76126), publishes the two servers in `runtime/`, builds the plugin and copies it to `BepInEx\plugins\MCPFM`. It generates a local `.codex/config.toml` using your interpreter and project path. If a different project config exists, the new settings go into `.codex/fm27.generated.toml` for manual merging.

If the matching plugin is already installed, omit `--game-dir` to build only the servers. Set `FM27_DOTNET` to the full path of `dotnet.exe` to use a custom SDK. The bootstrap also recognizes a project-local `.dotnet\dotnet.exe`.

3. Restart FM, load a career, open the tactics screen once and run the read-only check.

```powershell
.\.venv\Scripts\python.exe check_fm27.py
```

Look for the MCP handshake, your club, the game date and a squad count. With FM closed, the handshake still works and save-dependent checks are skipped.

## Use the overlay

```powershell
.\.venv\Scripts\pythonw.exe launch_coach.pyw
```

Use windowed or borderless mode. **Ctrl+Alt+F** toggles the overlay. Drag the title bar to move it. The tray icon brings it back if the shortcut is busy.

- **仅建议** asks for advice. Try `结合下一场对手、战术和体能，推荐首发和替补。`
- **预览后执行** enables previews. Try `预览将当前战术的心态调整为平衡，其余保持不变。`
- **核对方案** opens the proposed changes. **确认写入游戏** submits them. A chat message cannot approve a change.

Tactics and training previews expire after four minutes. Pause FM before a match preview. Live previews expire after 90 seconds and require another confirmation. Save, date and state checks can invalidate a proposal. Substitutions may wait for a stoppage. A failed write can be partial, so verify the game before retrying.

To use the read tools in Codex directly, open this repository as a trusted project after setup and start a fresh session. The generated configuration limits the project integration to `tools.toml`. The overlay uses its own session.

## Run the terminal tools

In the project directory, set a PowerShell variable for the virtual environment.

```powershell
$python = ".\.venv\Scripts\python.exe"
& $python manager.py call get_status
& $python manager.py inbox
& $python manager.py inbox --all
& $python manager.py schema answer_message
& $python manager.py call continue_game
```

`inbox` prints unread mail flagged as important, priority or mandatory. It omits routine mail unless you pass `--all`. Read mail through MCP, follow up on important items and periodically clear the unread counter. Reading alone leaves the counter unchanged. Some choices open game screens that still need your input.

For a reply, replace the sample ID and answer with values from your own save. Run the first command pair to see the available choices.

```powershell
'{"messageId":123}' | Set-Content -Encoding utf8 reply.local.json
& $python manager.py call answer_message --params reply.local.json
'{"messageId":123,"answer":2}' | Set-Content -Encoding utf8 reply.local.json
& $python manager.py call answer_message --params reply.local.json --apply
```

A write defaults to preview. `--apply` prompts for `YES` at the terminal. Some tools also ask for confirmation through MCP. `continue_game --apply` advances at most one game action and reports new mail. The game may jump several in-game days. It does not save for you. Review the next date before continuing.

Scouting tools include `scout_player`, `run_player_search` and `shortlist_player`. Use `manager.py schema TOOL` to inspect parameters. Database search types into FM's search box, so even searches require explicit confirmation. Handle negotiations, team talks and final lineup submission in the game.

### Match checkpoints and inbox housekeeping

```powershell
& $python manager.py watch 15
& $python manager.py watch 30 --pause
& $python manager.py inbox --all --mark-read
```

Watch one checkpoint per invocation, in the correct half, while the match is running. Available minutes are 15, 30, 60 and 75. Handle half-time and full-time in FM. The clock can skip ahead when the game fast-forwards.

The two optional click modes use Windows input. Type `CLICK`, switch to FM within six seconds and hover over **Pause** or **Mark all as read**. Keep FM in front and the pointer still. The helper checks the executable, window, save and pointer position. It cannot identify the button visually. A popup or moving control can change what gets clicked. Check the result yourself. Use the commands without these flags to avoid UI input.

### Match reports

```powershell
& $python export_matches.py 2026-08-03 2026-08-31 --friendlies | Set-Content -Encoding utf8 matches.csv
```

Dates are inclusive. The export includes opponents, scores, formation, xG, shots, shots on target, possession and xG per shot. It leaves xG per shot blank for zero shots. Shootout tallies are separate from match goals in FM. For substitutions and tactical spells, inspect `get_match` with a date parameter.

## Local data and troubleshooting

- The plugin listens on `localhost:5121` and the API on `localhost:5120`. Keep both local. The read-only tool list applies to the project MCP client. It does not protect the underlying HTTP endpoints.
- Check [plugin status](http://localhost:5121/status), [API health](http://localhost:5120/health) and `logs/api.log`. A game update may require rebuilding the plugin after BepInEx regenerates its interop files.
- The overlay uses your Codex account. Prompts, relevant history and tool output can be sent to the model. Usage counts against your account. Local conversation history and operation records are plaintext in `coach-data/`. The upstream API can retain match logs under `%LOCALAPPDATA%\MCPFM\tactic-logs`.
- If the overlay cannot find Codex, set `CODEX_APP_RUNTIME_CLI_PATH` to an installed `codex.exe`. Check `logs/coach-start.log` and `logs/coach-ui.log` if it fails to launch.

## Tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -v
```

Run after bootstrap. Tests publish an isolated copy of the upstream server and point it at a loopback fixture. They cover preview expiry, save changes, stale match state, confirmation dialogs, inbox pagination, click guards and CSV output. No live career or account is required. NuGet access may be needed on first build.

## Open-source credits

Built on [FootballManagerMCP](https://github.com/FootballManagerMCP/FootballManagerMCP), [BepInEx](https://github.com/BepInEx/BepInEx), [Codex CLI](https://github.com/openai/codex), [PyQt5](https://www.riverbankcomputing.com/software/pyqt/intro), [Qt](https://www.qt.io/), [Python](https://www.python.org/) and [.NET](https://github.com/dotnet/runtime). The original Python project has no separate license grant at this time. See [third-party notices](THIRD_PARTY_NOTICES.md) for authors, licenses, versions and upstream dependencies.

This is an independent fan project. Football Manager, the game files and the hosted AI service are separate products. No game assets, game assemblies, personal saves or login credentials are included.

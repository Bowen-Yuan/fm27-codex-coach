# Third-party software

## Upstream game integration

[FootballManagerMCP](https://github.com/FootballManagerMCP/FootballManagerMCP/tree/f88051c305be7d273cf180a111e1c36cb3e76126) by Leo Paradowski and contributors provides the BepInEx bridge, the HTTP API and the stdio MCP server. The installer pins commit `f88051c305be7d273cf180a111e1c36cb3e76126`. This project's Python layer calls those interfaces. The upstream repository is fetched during setup and stays outside this repository's tracked files.

The upstream [MIT license](https://github.com/FootballManagerMCP/FootballManagerMCP/blob/f88051c305be7d273cf180a111e1c36cb3e76126/LICENSE) is reproduced in [LICENSES/FootballManagerMCP.txt](LICENSES/FootballManagerMCP.txt).

## Tools and runtimes

| Project | Use | License / source |
| --- | --- | --- |
| [BepInEx](https://github.com/BepInEx/BepInEx) | Loads the FM bridge in the game. The upstream setup guide uses 6.0.0-be.791 for Unity IL2CPP x64. | [LGPL-2.1](https://github.com/BepInEx/BepInEx/blob/master/LICENSE) |
| [OpenAI Codex](https://github.com/openai/codex) | Local CLI and app-server protocol for the desktop assistant | [Apache-2.0](https://github.com/openai/codex/blob/main/LICENSE) |
| [Python](https://www.python.org/) | Clients, setup, tests and CSV export | [PSF license and notices](https://docs.python.org/3/license.html) |
| [PyQt5](https://pypi.org/project/PyQt5/) by Riverbank Computing | Desktop widgets, dialogs, tray and tests | [GPL v3 or Riverbank commercial license](https://www.riverbankcomputing.com/software/pyqt/intro) |
| [Qt 5](https://www.qt.io/) | GUI toolkit used by PyQt5 | [Qt licensing](https://www.qt.io/licensing/open-source-lgpl-obligations). Check the modules and distribution you install. |
| [.NET](https://github.com/dotnet/runtime) | Builds and runs the upstream services | [MIT and third-party notices](https://github.com/dotnet/runtime/blob/main/LICENSE.TXT) |
| [MCP C# SDK](https://github.com/modelcontextprotocol/csharp-sdk) | Upstream ModelContextProtocol package, version 0.8.0-preview.1 | [Apache-2.0 package](https://www.nuget.org/packages/ModelContextProtocol/0.8.0-preview.1) and [SDK license notices](https://github.com/modelcontextprotocol/csharp-sdk/blob/main/LICENSE) |

The game plugin also references [HarmonyX](https://github.com/BepInEx/HarmonyX) and [Il2CppInterop](https://github.com/BepInEx/Il2CppInterop) through BepInEx. The upstream API uses ASP.NET Core, ASP.NET API Versioning, FluentResults, Mapster, Microsoft.Extensions, Serilog and Swashbuckle. See the pinned [service projects](https://github.com/FootballManagerMCP/FootballManagerMCP/tree/f88051c305be7d273cf180a111e1c36cb3e76126/src/FootballManager) and [plugin project](https://github.com/FootballManagerMCP/FootballManagerMCP/blob/f88051c305be7d273cf180a111e1c36cb3e76126/src/Plugin/FootballManager.Plugin/FootballManager.Plugin.csproj) for dependency declarations.

These notices cover the named dependencies only. This repository does not redistribute Python, Qt, PyQt wheels, the .NET SDK, Codex binaries, BepInEx, the game or its generated interop assemblies. The hosted AI service and Football Manager are separate from their clients and plugins.

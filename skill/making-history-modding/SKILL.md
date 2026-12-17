---
name: making-history-modding
description: Mod Making History 1 (The Calm and The Storm) and Making History Gold with MHEditor 4.4 - where the games, scenarios and regionpacks live, starting the editor (MHEditor.exe, .bat launchers, python tools/editor_server.py, HTTP API), converting regionpacks and scenarios between MH1 and Gold, importing from MH2/TGW/SWW/HOI4/EU4/Pax Historia, editing regions, events (strPlayer), 3D models, scenario XML, regions.bin/borders.brd/regions.nts map formats (u_flag), and fixing "Error creating game". Use for any Making History / MH Gold modding, scenario, map, event or model task.
---

# Making History 1 & Gold modding with MHEditor 4.4

This guide is written for an LLM agent with shell access. Flags are copied from each tool's `argparse`; the commands were
tested on MHEditor 4.4 (source) against scratch copies (the long map-building scripts only with `--help`). When a step says
"GUI", a human (or you through the HTTP API, see below) clicks it in the editor.

**Where this guide is:** in the release zip, the folder `MHEditor\LLM_GUIDE\` (this `SKILL.md` + `reference\*.md`);
`MHEditor\Making_History_1_and_Gold_Editing_Skill.md` is a copy of this file only, so read the `reference/...` files from
`LLM_GUIDE\reference\`. In the source repository it is `skill/making-history-modding/`. As a Claude Code skill, copy the
folder to `~/.claude/skills/making-history-modding/`.

**Human users:** read `USER_GUIDE.md` (English) or `GUIA_DE_USO.md` (español) instead, next to `MHEditor.exe` in the zip.

## The games
| | MH1 | Gold |
|---|---|---|
| Full name | Making History: The Calm and The Storm | Making History Gold |
| Steam app id (launch) | `steam://rungameid/6250` | `steam://rungameid/371190` |
| Steam folder | `steamapps\common\Making History The Calm and The Storm` | `steamapps\common\Making History Gold` |
| Key in the tools | `mh1` | `gold` |

Same engine (Muzzy Lane, XML data + a few little-endian binaries) and the same folder layout. The **World map binaries are
byte-identical**; Gold has other terrain textures (less saturated), other engine defs and ScenarioDefaults, Gold-only units
(MotorizedInfantry2/3, MechanizedInfantry2/3, EarlyBombers, EarlyCruiser, EarlySubmarine), built-in partisans and 4 extra
scenarios (Blitzkrieg, Clash of Continents, Rise of the Reich, Southern Star). A scenario or regionpack made for one game
must be **converted** to run well in the other (`reference/scenario-conversion.md`, `reference/regionpacks.md`).
Making History II, The Great War (TGW) and The Second World War (SWW) are a different engine: the editor can *import* their
scenarios, not edit them.

## Where things are
The tools find each game in this order (`tools/gamepaths.py`): the folder chosen by hand in the editor (saved in
`<data folder>/editor_juego.json`), env `MH_GAME_MH1` / `MH_GAME_GOLD`, every Steam library (env `MH_STEAM_COMMON`, the
Steam registry keys, `libraryfolders.vdf`), the game's own registry entries, the Muzzy Lane installer folders
(`Program Files (x86)\Muzzy Lane Software\...`), and finally the usual folders on every drive. A folder counts only if it
contains `Modern Europe\system\scenarios`. Print what was found (run from the source root):
```
python -c "import sys; sys.path.insert(0, 'tools'); import gamepaths, json; print(json.dumps(gamepaths.info(), indent=1))"
```
(or `GET http://localhost:8765/api/game` while the editor runs). Inside a game folder:

| What | Path |
|---|---|
| Scenarios | `Modern Europe\system\scenarios\<scenario>\` |
| Scenario defaults (shared data of the official scenarios) | `Modern Europe\system\ScenarioDefaults\` (`sharedData*.xml`) |
| Regionpacks (maps) | `Modern Europe\system\DisplayLibraries\Maps\<pack>\` (`xml\`, `art\`) |
| Unit models / sprite tables | `Modern Europe\system\DisplayLibraries\SpriteLibraries`, `...\SpriteMaps`, models in `Modern Europe\system\UI\art\3D\` |
| Flags / icons | `Modern Europe\system\UI\art\2D\countries\<Nation>` |
| Engine defs | `system\game\` and `Modern Europe\system\game\` (actionDefs, accessorDefs, gameDefs, namespace, brainDefs, goalDefs) |
| Strings | `system\locale\<lang>\stringTableGame.xml`, `<scenario>\game\stringTable.xml` (Gold has no `esp` locale) |

Editor data folder (`MH_ROOT`; the source checkout root, or for the .exe the folder next to it / `Documents\MHEditor`):
`editor_proyecto*` (one editor project per regionpack: `editor_proyecto` = MH1 World, `editor_proyecto_<pack>`,
`editor_proyecto_gold`, `editor_proyecto_gold_<pack>`), `backup\` (original map files, conversion reports in
`backup\conversiones\`), `logs\` (game logs, API token), `MHEditor.log` (a server started with `--escenarios` writes it,
and `MHEditor.log.lock`, in that folder instead).

## Starting the editor
**Compiled** (release zip `MHEditor.<version>.zip`): run `MHEditor\MHEditor.exe` (Windows 10/11, WebView2). Menu
*Editors*: Map (regions), Scenarios, Images, 3D models. It serves on `http://localhost:8765` (env `MH_PORT` changes it).
The .exe has **no Python**: the `tools/*.py` commands in this guide need the source. With only the .exe, use the GUI, the
HTTP API or the MCP server (`MHEditor.exe --mcp`) below.

**Source** (GitHub repo, Python 3.12+): `pip install -r requirements.txt` (pywebview, shapely, numpy, Pillow, pyinstaller), then
one of:
| Launcher | What |
|---|---|
| `python tools/editor_server.py` | server + browser at `http://localhost:8765` |
| `Region Editor.bat` / `Scenario Editor.bat` | same, opening `/` or `/scenario` |
| `Editor (window).bat` / `Scenario Editor (window).bat` | own window without browser bars |
| `python tools/mheditor_app.py` | the .exe's window from source |

Pages: `/` map (region) editor, `/scenario` scenario editor, `/imagenes` (or `/images`) images, `/modelos` (or `/models`) 3D models.
`editor_server.py` options: `--puerto N` (port, default 8765), `--juego mh1|gold`, `--pack <regionpack>`, `--no-abrir`,
`--proyecto DIR` (map project, default `editor_proyecto`), `--respaldo DIR` (original-map backup), `--escenarios DIR`
(scenario folder instead of the game's; the server also writes `MHEditor.log` there). If the port is busy it says so and exits (it reuses the running editor).

**Work on copies** (always, when testing or experimenting):
```
python tools/editor_server.py --proyecto D:\work\proyecto --respaldo D:\work\respaldo --escenarios D:\work\escen --juego mh1 --no-abrir --puerto 8790
```
`--escenarios` only redirects the scenario editor (and the server's `MHEditor.log`). **Install** of a regionpack, regionpack conversion and the importers still
write to the game folders.

## Driving the editor through its HTTP API
Every POST needs the header `X-MH-Token` (GET does not); Host/Origin must be localhost. The token is in
`<data folder>\logs\mheditor_token_<port>.txt`, or set it yourself by starting the server with env `MH_API_TOKEN=<anything>`.
Bodies are JSON. Python avoids shell quoting problems:
```python
import json, urllib.request
B, TOK = 'http://localhost:8790', open(r'D:\work\root\logs\mheditor_token_8790.txt').read().strip()
get = lambda p: json.loads(urllib.request.urlopen(B + p).read())
post = lambda p, body: json.loads(urllib.request.urlopen(urllib.request.Request(
    B + p, json.dumps(body).encode(), {'Content-Type': 'application/json', 'X-MH-Token': TOK}, method='POST')).read())
print(get('/api/scen/validate?name=My%20Scenario')['issues'][:5])
```
A POST without the token gets HTTP 403. Useful routes (all tested):

| Route | Does |
|---|---|
| `GET /api/game`, `POST /api/game/select {game}` | games found / switch MH1-Gold |
| `GET /api/scen/list` | scenarios of the current game (or of `--escenarios`) |
| `GET /api/scen/validate?name=` | the scenario editor's **Validate** (`issues`: level, msg, id, fix) |
| `GET /api/scen/pack_check?name=&pack=` | does the scenario match a regionpack (`missing`, `extra`) |
| `GET /api/scen/pack_sync?name=&pack=` / `POST /api/scen/pack_sync {name, pack, switch, pop_mode}` | plan / apply **Adapt** (in memory) |
| `POST /api/scen/fix_event_players {name}` | **Set strPlayer on all actions** (in memory) |
| `POST /api/scen/save {name}` | write the scenario (answers `needs_fit` if it does not match its map: Adapt, or resend with `ignore_pack: true`; `needs_choice` if ScenarioDefaults changed: resend with `mode: "defaults"` or `mode: "new", new_name`) |
| `POST /api/scen/revert {name}` | drop unsaved changes |
| `POST /api/scen/convert {name, to, out, colors, infra, units_only, complete_new, remove_partisan_event, skip_images, regionpack}` | MH1<->Gold scenario conversion (`out` absolute = anywhere; relative = target game's scenarios) |
| `GET /api/xconvert/check?scen=&pack=` / `POST /api/xconvert {scen, scen_out, pack, pack_out, skip_images}` | region editor «Convert to Gold/MH1» (writes into the other game) |
| `POST /api/scen/event_template {name, kind, ...}` | event templates: `decision` (choices may carry `luck: [{pct, effects}]`), `peace`, `independence_turn {to, turn, grantor: 'owner'\|country, establish (Gold), no_alliance}`, `near_defeat {country, capital, lost, keep}`, … plus `repeat: once\|turn\|every:N\|silent` and `conditions: [{type: 'after', event, country, choice}]` (in memory) |
| `POST /api/scen/choice_add {name, id, label, effects}` / `POST /api/scen/choice_remove {name, id, choice}` | add / remove a choice of an existing event window (the last one cannot be removed; defaults move to a remaining choice) |
| `POST /api/scen/near_defeat_countries {name}` / `POST /api/scen/near_defeat {name, country, enable}` | the «Crisis al perder la patria» list (`countries`, `fixed` = the game's shared list) / add or remove a country |
| `POST /api/scen/rows_remove {name, ids}` | mass remove of wars, flows, military access, alliances, diplomacy rows |
| `POST /api/scen/levels {name, kind}` / `levels_save {name, kind, rows}` / `levels_preset {name, src}` | infrastructure levels (Transportation, Fortification, Agriculture); the first edit copies a shared ScenarioDefaults file into the scenario |
| `POST /api/scen/ai_global {name}` / `ai_global_save {name, values}` | global AI rules (peace, alliance score); `values.__bloc = {members, rivals}` writes «Bloque ideológico» AI goals |

## MCP server (AI clients use the editor directly)
`MHEditor.exe --mcp` (or `python tools/mh_mcp.py` from source) is a Model Context Protocol server over stdio: an MCP
client starts it and calls its tools. It runs the editor's own code in its own process, with no window and no HTTP
server. Options: `--juego mh1|gold` (default: the game last chosen in the editor); for tests, `--escenarios DIR` (scenario
copies) and `--salida DIR` (where conversions go). Env `MH_ROOT` = data folder. Logs go to stderr (or `logs\mcp.log`). Full reference with example calls: `reference/mcp.md`.

Claude Desktop (`%APPDATA%\Claude\claude_desktop_config.json`; Cursor `.cursor/mcp.json`, Cline and Windsurf use the same
`mcpServers` shape):
```json
{ "mcpServers": { "mheditor": { "command": "C:\\path\\to\\MHEditor\\MHEditor.exe", "args": ["--mcp"] } } }
```
From source: `"command": "python", "args": ["C:\\path\\to\\making-history\\tools\\mh_mcp.py"]`. Add `"--juego", "gold"` to
`args` or `"env": {"MH_ROOT": "C:\\path\\to\\data"}` if needed.
Claude Code: `claude mcp add --scope user mheditor -- "C:\path\to\MHEditor\MHEditor.exe" --mcp` (check with `claude mcp list`).
With a data folder, `-e` goes AFTER the server name (it takes several values and would swallow the name):
`claude mcp add --scope user mheditor -e MH_ROOT=C:\path\to\data -- "C:\path\to\MHEditor\MHEditor.exe" --mcp`.
VS Code `.vscode/mcp.json`: `{ "servers": { "mheditor": { "type": "stdio", "command": "C:\\path\\to\\MHEditor\\MHEditor.exe", "args": ["--mcp"] } } }`.

| Tool | Does | Writes |
|---|---|---|
| `game_info` | games found, current game, folders, SWW install, version, GUI editor running | no |
| `list_scenarios {game}` / `list_regionpacks {game}` | scenarios (detected game, regionpack) / packs and who uses them | no |
| `scenario_summary {scenario}` | regionpack, year, countries, regions, partisans, tilt, shared files, unsaved files | no |
| `validate_scenario {scenario, object_id, offset, max_issues}` | Validate; a `list_id`, each issue an `index`, fixable ones `fix_kind` + `choices` | no |
| `lint_events {scenario, prefix}` | event/AI checks only (strPlayer, types, region lists, wars, AI percents) | no |
| `apply_fix {scenario, list_id, issue, choice, new_region}` | the fix button of issue `index` of list `list_id` (`evplayer` = Set strPlayer on all actions); returns the renumbered list with a new `list_id` | memory |
| `pack_sync {scenario, pack, apply, switch, pop_mode, offset, max_items}` | Adapt to a regionpack: plan (regions to add, remove and rename, paged), or apply | memory |
| `save_scenario {scenario, mode, new_name, confirm, ignore_pack, defaults_mode}` | `new` = copy to a new folder with the changes; `in_place` needs `confirm: true` and is refused while the GUI has the scenario open; `discard` | yes |
| `convert_scenario {game, scenario, to, out_name, regionpack, ...}` | MH1<->Gold into a new folder + self-check | new folder |
| `check_conversion {game, scenario, source_game, source_scenario}` | `convert_scenario.py --comprobar` | no |
| `port_regionpack {game, pack, out_name}` | regionpack to the other game, new folder | new folder |
| `list_scenario_files {scenario, subdir, offset, max_items}` / `read_scenario_file {scenario, path, offset, max_bytes}` | files of one scenario folder (no paths outside it) | no |
| `game_log {action: start/stop/status/report, file}` | record the game's debug output / analyse `logs\juego_*.log` | logs only |
| `job_status {job}` | result of a call that answered `{"job": N, "running": true}` | no |

Rules: scenarios and packs are given by **name** (never a path). A `game` argument on a scenario tool switches the server's
game (it stays the default), which is refused while there are unsaved changes; `list_scenarios` / `list_regionpacks` only
read. `apply_fix` and `pack_sync apply` only change memory: run `save_scenario`. `apply_fix` needs the `list_id` of the
latest list: every fix renumbers the issues, and an index of an older list is refused. A call longer than about 40 s (first
load of a big scenario, conversions, ports) answers `{"job": N, "running": true}`: call `job_status {job: N}` until it
returns the result; other tools are refused meanwhile. If the client closes the connection meanwhile, the server finishes
that call before it exits (a conversion is not left half-made), unless the client kills it. A `pack_sync` plan is computed
once (it can take many minutes on a big pack) and later pages come from memory. Replies are capped (about 50,000
characters): page with `offset` / `max_issues` / `max_items` / `max_bytes`; a Validate page can end early, so continue at
`next_offset` while `more` is true. Messages are English where the editor has a translation, otherwise Spanish.
Map checks use the installed regionpack, not unsaved region-editor edits.

## Safety rules
- **Work on copies.** Copy the scenario (or pack) to a scratch folder, run the tools there (`--escenarios`, `--salida`,
  `--out`), and write to the game only when the user asked for that Save / Install / conversion.
- The editor writes to the game **only** on **Save scenario**, **Install**, a conversion or an import. Nothing is overwritten:
  conversions and ports refuse an existing target name.
- **Never edit other people's Workshop content in place** (`steamapps\workshop\content\...` or a scenario someone else
  published): Steam overwrites it and it is their work. Convert or copy it under another name; publishing a converted
  Workshop/MH2 scenario needs its author's permission.
- A scenario's regions must equal its regionpack's regions, or the game says *Error creating local game*. After any map
  change, **Adapt** the scenarios that use the pack.
- Don't "repair" user data unasked; report what Validate says and let the user choose.
- Launch the game through Steam, not `makehist.exe` (run directly it fails with a missing Steam.dll unless Steam is
  already running and signed in; signing in to Steam is the user's job):
  `start "" steam://rungameid/6250` (MH1) or `start "" steam://rungameid/371190` (Gold) from cmd, or
  `Start-Process "steam://rungameid/6250"` in PowerShell.
- MH1 shows dates before 1601 garbled in the scenario list and HUD: start scenarios in 1601 or later.

## Checking your work
1. Scenario editor **Validate** (or `GET /api/scen/validate`): 0 errors. Its fix buttons are listed in `reference/editor.md`.
2. Region editor **File → Validate the regionpack** for map edits.
3. `python tools/convert_scenario.py "<scenario folder>" --a mh1|gold --comprobar` (load checks of the target game).
4. `python tools/event_lint.py "<scenario>" [--gold] [--prefix X_]` (exit 0 = no errors, 1 = lint errors, 2 = bad usage, unknown scenario or
   malformed XML).
5. Load it in the game with the game log running (`reference/load-errors.md`).

## Reference files
- `reference/editor.md` — the three editors (map, scenario, images), Validate and its fix buttons.
- `reference/regionpacks.md` — regionpacks: files, creating (World, scratch, MH2/TGW/HOI4/EU4), **porting MH1<->Gold**, installing, Adapt, new regions.
- `reference/scenario-conversion.md` — MH1<->Gold scenario conversion; imports from MH2, TGW, SWW, HOI4, Pax Historia, EU4.
- `reference/events.md` — events, decisions, actions, strPlayer, what locks a turn, AI goals and war plans.
- `reference/models.md` — the 3D model editor (import .glb/.gltf/.obj/.zip, textures, linking, DisplayLibraries).
- `reference/scenario-xml.md` — the files of a scenario and their validity rules.
- `reference/map-format.md` — regions.bin (incl. **u_flag**), borders.brd, regions.nts, terrain textures.
- `reference/load-errors.md` — game log message → cause → fix.
- `reference/mcp.md` — the MCP server: client setup (Claude Desktop, Claude Code, VS Code, others), every tool with arguments and example calls, safety rules.

# MCP server: AI clients use the editor directly

MHEditor 4.4 includes a **Model Context Protocol** (MCP) server. An MCP client (Claude Desktop, Claude Code, Cursor, VS Code,
Cline, Windsurf...) starts it and calls its tools: validate a scenario, lint and repair events (strPlayer), apply Validate's
automatic fixes, adapt a scenario to a regionpack, save to a new folder, convert scenarios MH1 <-> Gold, port regionpacks,
check a conversion, read scenario files and analyse the game log. It runs the editor's own code in its own process: no
window, no HTTP server, no browser. It needs one of the games installed, like the editor.

## Starting it
| From | Command |
|---|---|
| Release zip | `MHEditor\MHEditor.exe --mcp` |
| Source | `python tools/mh_mcp.py` (Python 3.12+, `pip install -r requirements.txt`) |

You do not run it by hand: the client starts it and talks to it over stdin/stdout (JSON-RPC 2.0, one JSON object per line;
protocol versions 2025-06-18, 2025-03-26, 2024-11-05). Logs go to stderr, or to `<data folder>\logs\mcp.log` when there is
no stderr (the windowed exe).

| Option | Meaning |
|---|---|
| `--juego mh1\|gold` | game to start with (default: the game last chosen in the editor, or the installed one) |
| `--espera S` | seconds a call may take before it answers as a job (default 40); lower it for a client with a short timeout |
| `--escenarios DIR` | (tests) scenario folder instead of the game's; scenario backups go to `DIR\_respaldo`. It does not move the log: the MCP server writes no `MHEditor.log` (unlike `editor_server.py --escenarios`); its log stays on stderr or `<data folder>\logs\mcp.log` |
| `--salida DIR` | (tests) root for converted scenarios instead of the target game's scenarios folder |

Environment: `MH_ROOT` = data folder (projects, logs, backups); `MH_PORT` = port of the GUI editor if it is not 8765 (the
server asks it which scenarios are open, to refuse overwriting them).

## Client setup
Replace `C:\path\to\...` with your own paths. In JSON, every backslash is doubled. Restart the client after editing its
config.

**Claude Desktop** (`%APPDATA%\Claude\claude_desktop_config.json`). Cursor (`.cursor\mcp.json`), Cline and Windsurf use the
same `mcpServers` shape:
```json
{
  "mcpServers": {
    "mheditor": { "command": "C:\\path\\to\\MHEditor\\MHEditor.exe", "args": ["--mcp"] }
  }
}
```
From source: `"mheditor": { "command": "python", "args": ["C:\\path\\to\\making-history\\tools\\mh_mcp.py"] }`.
Optional: `"args": ["--mcp", "--juego", "gold"]`, `"args": ["--mcp", "--espera", "20"]`,
`"env": { "MH_ROOT": "C:\\path\\to\\data" }`.

**Claude Code** (`-e` must come AFTER the server name: it takes several values and would swallow the name):
```
claude mcp add --scope user mheditor -- "C:\path\to\MHEditor\MHEditor.exe" --mcp
claude mcp add --scope user mheditor -- python "C:\path\to\making-history\tools\mh_mcp.py"
claude mcp add --scope user mheditor -e MH_ROOT=C:\path\to\data -- "C:\path\to\MHEditor\MHEditor.exe" --mcp
claude mcp list
```

**VS Code** (`.vscode\mcp.json`):
```json
{ "servers": { "mheditor": { "type": "stdio", "command": "C:\\path\\to\\MHEditor\\MHEditor.exe", "args": ["--mcp"] } } }
```

**Any other MCP client:** a stdio server, command `MHEditor.exe` (or `python`), arguments `--mcp` (or the path of
`tools\mh_mcp.py`). The server announces itself as `mheditor` and sends short usage instructions in its `initialize` reply.

## Tools
Arguments in *italics* are optional. `game` is `mh1` or `gold`; default: the game the server works on (see `game_info`).
A `game` given to a scenario tool switches the server to that game and it stays the default (refused while there are unsaved
changes); `list_scenarios` and `list_regionpacks` only read and do not switch. Scenarios and regionpacks are given by
**name** (the folder name, as `list_scenarios` / `list_regionpacks` show it), never by path.

| Tool | Arguments | Does | Writes |
|---|---|---|---|
| `game_info` | none | games found, the server's game, folders, SWW install, MHEditor version, whether the GUI editor runs | no |
| `list_scenarios` | *game* | each scenario: detected game (by content), `installed_in`, `mismatch` (needs converting), regionpack | no |
| `list_regionpacks` | *game* | installed packs, the scenarios that use each, and `missing_but_used` | no |
| `scenario_summary` | scenario, *game* | regionpack, start year, countries, land/sea regions, partisans, tilt, external ScenarioDefaults files, unsaved changes | no |
| `validate_scenario` | scenario, *game, object_id, offset, max_issues* (100, at most 300) | the editor's Validate: `list_id`, errors, warnings, `more`, `next_offset`, issues `{index, level, msg, id, fix_kind, choices}` | no |
| `lint_events` | scenario, *game, prefix, offset, max_issues* | event/AI checks only (strPlayer, types, AI region lists, wars, AI percents); same format and `list_id` | no |
| `apply_fix` | scenario, list_id, issue, *game, choice* (0), *new_region, offset, max_issues* (50) | the fix button of issue `issue` of list `list_id`; returns notes, unsaved files and the renumbered list with a new `list_id` | memory |
| `pack_sync` | scenario, pack, *game, apply* (false), *switch* (true), *pop_mode* (`area`/`ref`/`ref_abs`), *offset, max_items* (50, at most 100) | Adapt to a regionpack: the plan (regions to add, remove and rename «X → Y (renombrada)», renames applied first and keeping their data; paged, with `add_count` / `remove_count` / `renamed_count`) or, with `apply`, applies it | memory |
| `save_scenario` | scenario, mode (`new`/`in_place`/`discard`), *game, new_name, confirm, ignore_pack, defaults_mode* (`defaults`) | writes or drops the in-memory changes | yes |
| `convert_scenario` | scenario, *game* (source), *to, out_name, regionpack* (`auto`/`nuevo`/`no`), *infra* (`auto`/`si`/`no`), *colors, units_only, complete_new, remove_partisan_event, skip_images* | MH1 <-> Gold into a NEW folder of the target game, then the converter's self-check | new folder |
| `check_conversion` | scenario, *game, source_game, source_scenario* | read-only load check of a scenario for a game (`convert_scenario.py --comprobar`) | no |
| `port_regionpack` | pack, *game* (source), *out_name* | regionpack to the other game, as a NEW folder in its Maps folder | new folder |
| `list_scenario_files` | scenario, *game, subdir, offset, max_items* (200, at most 400) | files of the scenario folder with size and, for XML, what each file is | no |
| `read_scenario_file` | scenario, path, *game, offset, max_bytes* (24000, at most 32000) | a text file inside the scenario folder, in chunks (`next_offset`); binaries give size and type only | no |
| `game_log` | action (`report`/`start`/`stop`/`status`), *file* | records the game's debug output; `report` analyses the newest (or the named) `logs\juego_*.log` | logs only |
| `job_status` | job | the result of a call that answered `{"job": N, "running": true}` | no |

`apply_fix` fix kinds: `capital`, `dip`, `range`, `dupe`, `nation`, `techunits`, `evplayer` (Set strPlayer on all actions:
repairs every event at once), `evcond`, `evreg` (choice «replace with another region» needs `new_region`), `landless`. Other
kinds shown in the list (such as `icon`) are GUI-only and refused.

## Example calls
Arguments of a `tools/call` request (`{"name": ..., "arguments": {...}}`):
```
game_info            {}
list_scenarios       {"game": "mh1"}
validate_scenario    {"game": "mh1", "scenario": "The Modern World Reloaded", "max_issues": 100}
lint_events          {"scenario": "The Modern World Reloaded", "prefix": "GENERIC_"}
apply_fix            {"scenario": "The Modern World Reloaded", "list_id": 7, "issue": 3}
apply_fix            {"scenario": "The Modern World Reloaded", "list_id": 8, "issue": 0, "choice": 0, "new_region": "Moscow"}
pack_sync            {"scenario": "My Scenario", "pack": "WorldMoreRegions"}
pack_sync            {"scenario": "My Scenario", "pack": "WorldMoreRegions", "apply": true}
save_scenario        {"scenario": "The Modern World Reloaded", "mode": "new", "new_name": "The Modern World Reloaded fixed"}
save_scenario        {"scenario": "My Scenario", "mode": "in_place", "confirm": true}
save_scenario        {"scenario": "My Scenario", "mode": "discard"}
convert_scenario     {"game": "mh1", "scenario": "My Scenario", "to": "gold", "out_name": "My Scenario Gold"}
check_conversion     {"game": "gold", "scenario": "My Scenario Gold", "source_game": "mh1", "source_scenario": "My Scenario"}
port_regionpack      {"game": "mh1", "pack": "WorldMoreRegions", "out_name": "WorldMoreRegions Gold"}
list_scenario_files  {"scenario": "My Scenario", "subdir": "game"}
read_scenario_file   {"scenario": "My Scenario", "path": "game/events.xml", "offset": 0}
game_log             {"action": "start"}
job_status           {"job": 4}
```
A typical repair: `validate_scenario` -> `apply_fix` (kind `evplayer`, with the `list_id` just returned) -> `validate_scenario`
again -> `save_scenario` mode `new`. Then load the copy in the game with `game_log start`, ask the user to load it, `game_log
stop`, `game_log report`.

## Behaviour
- **One list at a time.** `apply_fix` needs the `list_id` of the latest list of that scenario: every fix renumbers the
  issues, and an index of an older list is refused. A bad input (missing `new_region`, unknown region, unsupported kind) is
  refused and the list stays valid.
- **Jobs.** A call longer than `--espera` (about 40 s: first load of a big scenario, conversions, ports, the first
  `pack_sync` plan of a big pack) answers `{"job": N, "running": true}`. Call `job_status {"job": N}` until it returns the
  result. Every other tool is refused meanwhile, and a running job cannot be cancelled. If the client closes the connection,
  the server finishes the job before it exits; only killing the process can leave a half-made folder.
- **Pages.** Replies are capped at about 50,000 characters. Page with `offset` and `max_issues` / `max_items` / `max_bytes`.
  A Validate page can end before `max_issues`: continue at `next_offset` while `more` is true. Indexes are absolute, so
  `apply_fix` works with any page. A `pack_sync` plan is computed once and later pages come from memory (recomputed after a
  fix, save, discard or game switch). Tools that are not paged (`scenario_summary` of a huge scenario, a long `game_log`
  report) are cut at the cap with a note.
- **Language.** Messages are English where the editor has a translation, otherwise Spanish.
- Map checks use the installed regionpack, not unsaved region-editor edits.

## Safety rules
- Names only: a scenario, pack or file path that leaves its folder is refused; `read_scenario_file` and
  `list_scenario_files` stay inside the scenario folder.
- `apply_fix` and `pack_sync apply` change memory only. Nothing is written until `save_scenario`.
- `save_scenario` mode `new` (recommended) writes a copy under `new_name` next to the original, which stays untouched.
  Mode `in_place` overwrites the scenario and needs `"confirm": true`; it is refused while the GUI editor has that scenario
  open (its next Save would overwrite the change). Only use it when the user asked for it.
- A save that would break loading answers instead of writing: `needs_fit` (the scenario does not match its regionpack:
  `pack_sync`, or resend with `ignore_pack: true`) or `needs_choice` (shared ScenarioDefaults files changed, which affects
  other scenarios: use mode `new`, or resend in place with `defaults_mode: "defaults"`).
- `convert_scenario` and `port_regionpack` always create NEW folders and refuse an existing name. With `regionpack: auto`
  or `nuevo`, a conversion can also port the regionpack into the target game's Maps folder.
- The server never changes the game the GUI editor remembers, and keeps its own in-memory copy of a scenario: changes made
  in the GUI and over MCP at the same time are not merged.
- Ask the user before writing to their game folders, as in the main guide's safety rules (`SKILL.md`).

# Load errors ("Error creating game" / "Error creating local game") and turns that lock

## 1. Check before loading
- Scenario editor **Validate** (or `GET /api/scen/validate?name=<scenario>`): fix every `error` (buttons in `editor.md`), then
  **Save scenario**. Saving any scenario in the editor also runs `Store.fix_load_errors` for the known XML cases below.
- Region editor indicator «✓ matches the map» (or `GET /api/scen/pack_check?name=&pack=`).
- Converted scenarios: `python tools/convert_scenario.py "<scenario folder>" --a mh1|gold --comprobar`.
- Events: `python tools/event_lint.py "<scenario>" [--gold]`.

## 2. Record the game log while loading
The game writes its errors with `OutputDebugString`, not to a file. Capture them:
- Editor: Validate → **🩺 The game does not load it…** → **Start recording** (works in MHEditor.exe too), load the scenario in
  the game, then **Read the latest log**.
- Source: `Game Log.bat` or `python tools/game_log.py` (`--todos` = all processes, not only the game). Leave it open, start the
  game through Steam, reproduce the problem, stop with Ctrl+C. Only one listener at a time (close DebugView). The log goes to
  `<data folder>\logs\juego_<date>.log`.
- Analyse: `python tools/game_log_report.py [file.log]` (default: the newest `logs\juego_*.log` of the data folder). It prints
  JSON: each load attempt (`scenario`, `result` ok/error, the failed `stage`, grouped `problems` with explanation and fix).
  With no log it prints `{"file": null, "attempts": []}`.

## 3. Message → cause → fix
| Symptom / log message | Cause | Fix |
|---|---|---|
| Region not part of the map; scenario regions missing or extra | Scenario regions ≠ regionpack regions (map edited, region renamed, wrong pack) | **Adapt** the scenario to its pack, or fix `RegionRename`; Validate lists missing/extra |
| `Found player named "X" but there wasn't a PlayerData named that` → `failed on InitGameValidateCountries` | player*.xml discarded: usually a loose `DipRelInitialValue` (`objDipRelInitialValues is not defined in type MEPlayerData`), or the file isn't registered in game.xml | Move DipRelInitialValue into `DipRelInitialValueList`; register the player file in game.xml (Save does the first) |
| Duplicate player: two `Player` with one name in gamestate.xml, or duplicated alias/file in game.xml | Nation created or copied twice | Keep one Player and one GO entry per nation (Validate lets you pick which) |
| `"COUNTRYTYPE_MINOR" is not valid … eCountryType` | Invalid enum | PLAYABLE / FEATURED / NON_FEATURED (Save fixes it) |
| `"SID.…" is not valid … sidShortDescription` | Missing string | Add the SID to `<scenario>\game\stringTable.xml` (empty text is fine; Save creates it) |
| `projects which didn't ever have their pre-reqs met: X` → research state fails | Completed project with an uncompleted prerequisite | Complete the prereqs or set bCompletedByDefault (Save completes them) |
| `Error creating game`, stops at InitSharedData; log names a Gold-only type (`ActEstablishCountry`, `PlayEventUnitCompleted`, `nLandDefenseHitPercent is not defined in type`) | Gold scenario copied to MH1, or converted with a converter older than 4.4 | Convert with `convert_scenario.py --a mh1` (4.4+); check with `--comprobar` |
| Research setup aborts after MH1<->Gold copy | Production retired by two projects | `convert_scenario.py` sets `bMayAlreadyBeUnavailable`; convert instead of copying |
| `Error loading area map data for map W` → `Couldn't find area map` | `strMapName` points to a pack not installed in this game | Install/port the pack (`regionpacks.md`), or switch the scenario to another pack and Adapt |
| Map without political colours or icons | Empty `strMapViewsName` | `UnifiedMapViews` (the converter sets it) |
| Units not drawn / sprite table rejected | MKD tables name sprites the scenario's sprite libraries lack | convert with `convert_scenario.py`; the 3D model editor adds missing game sprites |
| Sea region red, game closes when clicked | Sea with u_flag 0 | u_flag = 1 on every sea (`map-format.md`) |
| Region invisible / unselectable | Clockwise triangles in regions.nts | **Install** normalises; `fix_region_types.py` on the project |
| Border lines shooting to (0,0) | Zero-length steps / non-shared edges in borders.brd | Re-save from the editor; check with `python tools/check_map.py <orig pack> <new pack>` |
| Game starts but a turn never ends; log «Couldn't find ID of player country», «Can't find player … ActAlterProperty» | Event action without strPlayer, or an event changing an object property | Validate → **Set strPlayer on all actions**; remove the property change (`events.md`) |
| A starting war disappears | A country of the war is in an alliance the war does not name | Put that alliance on its side (Validate flags it) |
| Scenario list / HUD shows a garbled date (MH1) | Start date before 1601 | Start in 1601 or later |

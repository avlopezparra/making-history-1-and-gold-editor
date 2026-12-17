# Scenario conversion (MH1 <-> Gold) and imports from other games

## MH1 <-> Gold: `tools/convert_scenario.py`
A scenario made for one game loads in the other only after its shared data, research, units and sprites are adapted. The
converter always works on a **copy**; the original is never touched.

```
python tools/convert_scenario.py "<scenario folder>" --a mh1|gold [--de mh1|gold] [--salida "<new folder>"]
       [--colores] [--infra auto|si|no] [--solo-unidades] [--no-completar-nuevas] [--mantener-evento-partisanos]
       [--sin-imagenes] [--regionpack auto|nuevo|no]
python tools/convert_scenario.py "<scenario folder>" --a mh1|gold --comprobar
```
| Flag | Meaning |
|---|---|
| `"<scenario folder>"` | full path of the scenario folder (quote it) |
| `--a` | target game (required) |
| `--de` | source game. Needed when the folder is not inside an installed game (a scratch copy): otherwise `ValueError: no sé de qué juego es el escenario` |
| `--salida` | output folder (default: `<target game>\Modern Europe\system\scenarios\<same name>`). Refuses an existing folder. If the name differs, `scenario.xml` / `scenarioInfo.xml` get the new name (two scenarios with one name show as one in the game menu) |
| `--colores` | nation colours -> the target palette (Gold's are less saturated): the nation's colour in the target's official scenarios, else a colour table |
| `--infra auto\|si\|no` | TransportationLevel nCost / nMaintenanceCost ÷10 in `sharedData.xml`. `auto` (default) only if the population is > 1.5× the target's biggest official scenario and the costs are not already lowered |
| `--solo-unidades` | merge only `sharedDataUnitTemplates.xml`, `sharedDataUnitTemplateSprites.xml` and the sprite tables (the old Steam guide's way) |
| `--no-completar-nuevas` | don't complete the target's new research whose prerequisites the country already has |
| `--mantener-evento-partisanos` | keep MH1's `sharedDataPartisans.xml` registered when going to Gold |
| `--sin-imagenes` | don't copy images in subfolders (`ui/` flags, portraits), except those the scenario's own `ui/MediaPack.xml` and `ui/UnitTemplateIconTable.xml` cite (also in the `../../../ui/art/...` form); the root ones (Title, Button) and `ui/art/3D` model textures are always copied |
| `--regionpack auto\|nuevo\|no` | `auto` (default): port the scenario's pack if the target lacks it, or under «<pack> <Gold/MH1>» if the target's has other regions; `nuevo`: always port under «<pack> <game>» and switch the scenario to it; `no`: leave the map alone |
| `--comprobar` | only run the load checks of the target game on an already converted scenario (no copy) |

**Writes:** the output folder, a JSON report in `<data folder>\backup\conversiones\` and, with `--regionpack auto|nuevo`,
possibly a new pack in the target game's `Maps` (`regionpacks.md`). To keep the game untouched while testing: copy the
scenario to a scratch folder, pass `--de`, `--salida <scratch>` and `--regionpack no`.

**What it fixes automatically:** three-way merge of every `sharedData*.xml` and `DisplayLibraries\MKD*.xml` (source default
vs scenario vs target default: target content + the author's changes); shared data registered outside the folder that the
target lacks is copied in; unit upgrades adapted; research: new prerequisites completed (LightBombers -> EarlyBombers…),
projects the target lacks removed, `bCompletedByDefault` on new prerequisites, productions retired twice get
`bMayAlreadyBeUnavailable`; Gold-only unit templates replaced going to MH1 (MotorizedInfantry2/3 -> MotorizedInfantry,
EarlyBombers -> LightBombers, EarlyCruiser -> BattleCruiser, EarlySubmarine -> ElectricDieselSubmarine, Partisans -> Militia);
objects and properties of Gold-only engine types (e.g. `ActEstablishCountry`, `PlayEventUnitCompleted`,
`nLandDefenseHitPercent`) removed going to MH1 and listed in the summary (the self-check reports any left as an error);
MH1 partisan event unregistered going to Gold; `fileMapProperties` follows `strMapName`; empty `strMapViewsName` ->
`UnifiedMapViews`; sprites used by the MKD tables but missing are copied from the target; `ui/UnitTemplateIconTable.xml` and
`ui/MediaPack.xml` get the target's missing entries; the known load errors (`load-errors.md`).

**Output (tested, MH1 -> Gold):**
```
D:\work\src\TPOA -> D:\work\out\TPOA_gold
  investigación añadida: {'EarlyBombers': 9, 'EarlyCruisers': 9, 'EarlySubmarines': 8}
  colores: {'nacion': 93}
  infraestructura: sin cambios (población 2176904709, máx. del juego 2250517970)
  nota: nombre en scenario.xml y scenarioInfo.xml: TPOA_gold
  comprobación: 19 de 19 bien
  informe: ...\backup\conversiones\TPOA - mh1 a gold - <date>.json
```
Lines starting `PROBLEMA (el juego puede no cargarlo)` are errors to fix before playing; `aviso:` lines are warnings.
`--comprobar` prints one line per check (`ok` / `aviso` / `error` + key + message), e.g. `xml`, `archivos`, `nombre`, `mapa`,
`regiones`, `arte_mapa`, `minimapa`, `investigacion_*`, `plantillas`, `ui_iconos`, `partisanos`.

### In the editor
Scenario editor (open the scenario) → **Export to Gold…** / **Export to MH1…** → dialog «Convert scenario»: target game,
new folder (in the target's scenarios), What to merge (all / units only), Colors (checkbox, off by default), Infrastructure
(auto / ÷10 / leave), New research, MH1 partisan event, Images (default: don't copy), Regionpack (map) (auto / new name / no)
→ **Convert**, then «Switch to Gold and open …». The region editor's **⇄ Convert to Gold/MH1** converts the scenario and/or
its pack together. API: `POST /api/scen/convert` (`SKILL.md`). Scenario editor **Colors** tab: **Gold palette** / **MH1 palette**
recolours the open scenario only.

The scenario editor shows an MH1 or Gold icon next to the scenario: which game its content is for (Gold if its unit templates
have `nLandDefenseHitPercent` or Gold-only units). An MH1 scenario sitting in Gold's folder (or the reverse) needs converting.

### What to check after converting
1. The summary shows `comprobación: N de N bien` and no `PROBLEMA` line; rerun `--comprobar` after hand edits.
2. Open it in the target game's scenario editor: **Validate** → 0 errors (`editor.md`).
3. The pack: `strMapName` must exist in the target's `Maps`, and the region editor indicator shows «✓ matches the map».
4. Nation flags/portraits: with images skipped, those the scenario's own ui tables cite are still copied and the self-check
   warns about table entries whose image is missing; custom nations need their other `ui` art copied.
5. Load it in the game (`steam://rungameid/371190` Gold, `6250` MH1) with the game log on (`load-errors.md`).

## Imports from other games (scenario editor → «⇪ Import from another game…»)
Each importer creates a **new MH1 scenario** in the scenario folder the editor uses (the game's, or `--escenarios`), on a
special regionpack that must be installed in MH1. If the pack is missing but its editor project exists, the dialog offers to
install it. They read the other game's files; nothing of the other game is changed. Convert the result to Gold afterwards if needed.

| Source | Pack | What comes over | Not converted |
|---|---|---|---|
| **Making History II** (game + Workshop) | `WorldMoreRegions` / `WorldMoreRegionsRivers` | nations (name, colour, government, culture, flag), owners/controllers, population, terrain, culture, historic nations, cities (IPUs, ports, capitals), resources, armies/fleets/air forces (template scenario's units), the research they need, wars and alliances | trade agreements, relation levels, MH2 research |
| **The Great War**, **The Second World War** | `WorldTGW` if installed (regions by name), else WorldMoreRegions(+Rivers) via `tools/data/tgw_sww_regions.json` | as MH2; governments -> MH1 governments; WWI units -> oldest matching MH1 type; colonies -> surrendered nations; 3 tiers of playability by industry; period flags | balloons, airships, colliers, seaplane tenders; MH1 shared events about missing countries are dropped |
| **Hearts of Iron IV** (game or a mod that keeps HOI4's map) | `WorldHOI4` | bookmark 1936 or 1939: state owners, population (manpower), cities (victory points), capitals, factories -> IPUs, naval bases -> ports, oil and metals, colours, governments, names, flags | units, research, focuses, diplomacy |
| **Pax Historia** preset | any pack of the chosen base scenario | political map over an MH1 base scenario (each land region -> the Pax country covering most of it); new countries with Pax colour and flag; start date | population, cities, units, research, diplomacy stay the base scenario's |
| **Europa Universalis IV** (CLI only) | `WorldEU4` | see below | units, diplomacy, religion, culture |

Dialog fields: source game; source scenario (MH2/TGW/SWW), source (HOI4 game or mod) and date, or the Pax preset file; the
target regionpack; the MH1 template / base scenario; the new scenario's folder name and display name.
API equivalents: `POST /api/scen/mh2_import {game: mh2|tgw|sww, src, pack, name, template, display}` (sources from
`GET /api/scen/mh2_list?game=`), `POST /api/scen/hoi4_import {src, date, name, template, display}` (sources from
`GET /api/scen/hoi4_list`), `POST /api/scen/pax_import {preset, base, name, display}`.

**Pax Historia**: it has no export. The dialog (or `GET /api/scen/pax_snippet`) gives a short snippet to paste in the
browser console on the preset's map after «Play now»; it saves `pax_<id>.json`. The importer downloads the preset's public
map geometry (map-geometry.paxhistoria.co), so it needs internet.

**MH2/TGW/SWW Workshop scenarios** are their authors' work: converting for your own use is fine; publishing the result needs
their permission.

### Europa Universalis IV: `tools/eu4_import.py`
```
python -u tools/eu4_import.py "<new scenario name>" --eu4 "<EU4 install folder>" [--fecha 1444.11.11] [--escenarios "<scenario folder>"] [--extras]
```
- Always pass `--eu4` (the default is the maintainer's path). `--fecha` = EU4 history date (default `1444.11.11`).
  `--escenarios` writes into that folder instead of the game's (use a scratch folder to test). `--extras` only adds decals,
  era, armies, diplomacy and playable nations to a scenario this tool already imported.
- Needs `WorldEU4` installed in MH1. Province history -> owner, controller, capital (city), development -> population,
  production -> IPUs, trade goods (iron/copper/gold -> Metals, coal -> Coal), cores -> historic countries; land owned by
  nobody -> the non-playable «Uncolonized». Slow (many minutes).
- MH1 shows dates before 1601 garbled: set the scenario's start date to 1601 or later in Global Data.

### SWW mod from WorldHOI4: `tools/sww_port.py`
The reverse direction: builds a Making History: The Second World War mod with the WorldHOI4 map and an SWW scenario fitted to it.
```
python tools/sww_port.py --out "<work folder>" [--pack "<...>\Maps\WorldHOI4"] [--scenario "Building for War"] [--name "<mod name>"] [--reuse] [--install]
```
Always pass `--out` (default is the maintainer's path; the mod folder under it is deleted and rebuilt). `--install` copies the
mod to `<SWW>\content\mods` only if it has no errors and the folder does not exist yet.

## Checking an imported scenario
Open it in the scenario editor → **Validate**; region editor indicator «✓ matches the map»; load it in the game with the log
on. The import report lists what was skipped.

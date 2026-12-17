# Regionpacks: create, convert MH1 <-> Gold, install, adapt scenarios, edit regions

## What a regionpack is
A folder `Modern Europe\system\DisplayLibraries\Maps\<pack>\` of one game:
```
<pack>\xml\map.xml            names the binaries, world bounds, RegionRename / CanalRegions / ConnectedRegions /
                              DisconnectedRegions / FoggingLinkedRegions
<pack>\xml\properties.xml     map display properties (Gold's differs slightly from MH1's)
<pack>\xml\regions.bin        region logic: names, type, u_flag, centres, neighbours, move points
<pack>\xml\borders.brd        border lines
<pack>\xml\regions.nts        3D meshes (display / picking / selection)
<pack>\art\OperationalTerrain\OperationalTerrain-CC-RR[-01..-04].tga   312 background tiles + 4 mipmaps each (headerless DXT5)
<pack>\art\MiniMap.tga, <pack>\art\StrategicTerrain.nif
<pack>\changelog.json         (editor) every change since the base map; lets «Adapt» move scenarios onto this pack
<pack>\proyeccion.json        (optional) real lon/lat -> map frame, for packs drawn in another projection (WorldHOI4, WorldEU4)
<pack>\poblacion.json         (optional) reference population per region (offered as «pop_mode» when adapting)
```
Formats: `map-format.md`. A scenario chooses its pack in `scenario.xml`: `strMapName` = folder name and
`fileMapProperties` = `/../Modern Europe/system/DisplayLibraries/Maps/<pack>/xml/properties.xml`. Stock packs: `World` and
`WorldPublicPanamaCanalAndSuez`. The map is shared by every scenario on the pack: a change shows in all of them.
The scenario's regions must be exactly the pack's regions (names after `RegionRename`), otherwise *Error creating local game*.

The region editor works on an **editor project** per pack, never on the game folder: `editor_proyecto` (MH1 World),
`editor_proyecto_<pack>`, and with Gold `editor_proyecto_gold`, `editor_proyecto_gold_<pack>`. **Save** writes the project;
**Install** copies it into the game.

## Create a regionpack
### From World (or any installed pack) — GUI
1. Region editor (`/`), pick the game (MH1/Gold) and **Regionpack** = `World`.
2. Turn on **Edit shape**, edit (draw, Cut, create, merge, rename, delete regions…), **Save** (to the project).
3. **Install** → dialog «Where to save the map changes?»: *the current regionpack* or *a new regionpack (copy of the
   current)* with a name, plus the scenarios that will switch to it (their `scenario.xml` is rewritten and they are
   adapted). Asked once per project. Never install over `World` unless the user wants every World scenario changed.
- **Save as…** (File) duplicates a pack under another name without touching the original (installed pack: copies the game
  folder and optionally the project; uninstalled one: only the project).
### From scratch (fictional world) — GUI
**+ New** next to the Regionpack selector (`tools/new_pack.py`): a project with 0 regions (or one «World Ocean» / «World Land»
region), background in sea colour or an imported image (World proportion 360°×195°, e.g. 6144×3328 px). Nothing is
written to the game until **Install**, which needs at least 1 region and creates a new `Maps\<name>` folder. The editor
offers to create an empty scenario on it; nations are created from the new-region dialog («➕ New nation…»).
### From other games (maintainer build scripts)
These scripts rebuild the special packs the importers use. They need the other game's files and write **an editor project,
never the game**; then open the project in the region editor and **Install** it (MH1 or Gold). Several use hard-coded work
folders of the maintainer's PC (`D:\...`): read the script's constants before running it.

| Pack | Used by | Build |
|---|---|---|
| `WorldMoreRegions`, `WorldMoreRegionsRivers` (made from MH2's map) | MH2 / TGW / SWW importer | not built by these tools: existing community packs; install them like any pack |
| `WorldMH2` (World subdivided like MH2, experimental) | — | `python -u tools/mh2_build_pack.py [--resume] [--retry] [--finish] [--no-water] [--limit N] [--only NAME ...] [--water]` (hours; output `mh2/WorldMH2/`), then `python tools/mh2_install.py` (game closed; copies World -> `Maps\WorldMH2` + the new map; refuses if it exists). See `tools/MH2_REGIONPACK.md` |
| `MH2World2` (experimental) | — | `python -u tools/mh2_make_world2.py [--resume] [--retry] [--limit N]` (editor project `editor_proyecto_MH2World2`) |
| `WorldTGW` (TGW/SWW map) | TGW / SWW importer (falls back to WorldMoreRegions) | `python -u tools/tgw_make_pack.py "<...>\The Great War\content\Making History TGW" [--step all\|rename\|new\|delete\|reshape]` (needs the `WorldMoreRegionsMH2` editor project); `python tools/tgw_region_map.py "<TGW content folder>"` rebuilds `tools/data/tgw_sww_regions.json` |
| `WorldHOI4` (HOI4 states) | HOI4 importer, Pax Historia | `python tools/hoi4_geojson.py "<path>\1936.svg"` (MapChart SVG) then `python -u tools/hoi4_make_pack.py [--solo-changelog]` |
| `WorldEU4` (EU4 provinces) | EU4 importer | `python -u tools/eu4_geojson.py "<MapChart_Map.svg>" [--eu4 "<EU4 folder>"] [--out <work folder>]` then `python -u tools/eu4_make_pack.py [--solo-changelog] [--solo-fondo]` |

All of them can be stopped and relaunched (they skip finished work). The resulting `changelog.json` says which World
region each new region comes from (`madre`, `equivale`), so **Adapt** can move World scenarios onto the pack.

## Convert (port) a regionpack between MH1 and Gold
The map binaries are the same format in both games; only the textures differ. Porting = copy `xml\` and rebuild `art\`
from the target game's World, carrying over the tiles the pack changed with a colour table (MH1 -> Gold or back).

### CLI: `tools/port_regionpack.py`
```
python tools/port_regionpack.py <pack> --de mh1|gold --a mh1|gold [--nombre "<new name>"]
```
- `<pack>`: folder name in the source game's `Maps` (quote names with spaces). `--de` source game, `--a` target game,
  `--nombre` name in the target (default: the same name).
- It writes **into the target game's** `DisplayLibraries\Maps\<name>` (built in `<name>.parcial`, renamed at the end, so a
  failed run leaves nothing). It **refuses an existing target** (`ValueError: ya existe ... (no se sobrescribe)`) and a missing
  source (`ValueError: no existe el regionpack X en MH1`).
- Copies `regions.bin`, `borders.brd`, `regions.nts`, `map.xml`; `properties.xml` from the target World if the pack's is the
  stock one; `changelog.json` and `proyeccion.json`; the pack's own `MiniMap.tga` if it has one; the target World's `art\`
  with each changed tile ported (`port_tiles`), or copied as is when almost the whole tile is the pack's own background.
- Output (tested), then a Python dict:
  ```
  TestPack: 1 texturas cambiadas respecto al World original de MH1
  properties.xml de Gold
  creado ...\Making History Gold\Modern Europe\system\DisplayLibraries\Maps\TestPack
  {'texturas_trasladadas': 1, 'texturas_copiadas': 0, 'regionpack': '...\\Maps\\TestPack'}
  ```
- To try it without touching the games, point the tools at scratch copies: `MH_ROOT=<scratch>\root`,
  `MH_GAME_MH1=<scratch>\games\mh1`, `MH_GAME_GOLD=<scratch>\games\gold` (each needs `Modern Europe\system\scenarios` and
  `Modern Europe\system\DisplayLibraries\Maps\World` with `xml\` and `art\`).
- Large packs with a whole new background (WorldTGW, WorldEU4) take minutes and several GB of RAM.

### GUI
- Region editor top bar **⇄ Convert to Gold** / **⇄ Convert to MH1** (the other game must be installed): tick *Regionpack
  «X»* and/or *Scenario «Y»*, choose the names in the target, optional «Do not copy the scenario images», then
  **Convert and write to Gold/MH1**. It converts what is **installed** (uninstalled project changes don't go) and never
  overwrites. If both are ticked and the pack is renamed, the converted scenario points to the renamed pack.
- Scenario editor **Export to Gold…** / **Export to MH1…** converts a scenario and, with «Regionpack (map)» = *auto*, also
  its pack when the target lacks it or has different regions (see `scenario-conversion.md`).

### Check the result
1. The folder exists in the target: `Modern Europe\system\DisplayLibraries\Maps\<name>\xml\regions.bin` and `art\OperationalTerrain\` (1560 files for a full pack).
2. The geometry is unchanged: `python tools/check_map.py "<source pack>" "<target pack>"` must print
   `pasos de longitud cero: 0`, `bordes cambiados o nuevos: 0 de N` and `bordes que NO son exactamente las aristas compartidas: 0`.
3. In the editor switch to the target game, choose the pack: **File → Validate the regionpack**; scenarios using it must show
   «✓ matches the map».
4. Converted scenarios that use it: `python tools/convert_scenario.py "<scenario>" --a <target> --comprobar`, then load in game.

## Install
- **Install** in the region editor copies the project to the game (first time: asks current vs new pack, and which scenarios
  switch). It also normalises triangles to counter-clockwise and coast flags (`new_region.normalize_map`), keeps the original
  files only when started with env `MH_RESPALDOS=1` (otherwise the changelog and undo are the backup), copies
  `changelog.json` into the pack and warns about scenarios that no longer match.
- Importer packs: if the importer's pack is not installed but its editor project exists, the import dialog offers to install it.
- Manual install of a pack folder made for the **same** game: copy it to `Maps\<name>` with the game closed. For the other
  game, port it (above) instead of copying (textures differ).

## Adapt scenarios to a pack («Adecuar», pack_sync)
Adapting moves a scenario to a pack and adds/removes regions so they match, using the pack changelog (owner, controller,
terrain, population share, historic countries chosen when each region was created). Between two modded packs it uses
geometry overlap: surplus area goes to the region of the new map it overlaps most; missing area comes from the region that
held it. Renamed regions (changelog or `RegionRename`) are renamed, not recreated. Cities, resources and units move with the area.
- Region editor: next to **Scenario**, «✓ matches the map» or «⚠ missing N / extra M» with **Adapt**; then **Save scenario**.
- Scenario editor: **Map compatibility…**, or **Global Data › Regionpack** (choose the pack, **Adapt according to the
  changelog**), or the Regionpack selector in the bar. Then **Save scenario**.
- If new regions have no owner and no source region, Adapt opens «Countries of the new regions» to assign them.
- API (in memory until saved): `GET /api/scen/pack_sync?name=<scen>&pack=<pack>` (plan: `remove`, `add`, `renamed` «X → Y (renombrada)», applied first, keeping their data) →
  `POST /api/scen/pack_sync {"name", "pack", "switch": true, "pop_mode": "area"|"ref"|"ref_abs"}` → `POST /api/scen/save {"name"}`.
  `pop_mode`: `area` (default) splits the source region's people by area; `ref`/`ref_abs` use the pack's `poblacion.json`.
- Check: `GET /api/scen/pack_check?name=&pack=` returns empty `missing` and `extra`.

## Editing regions (region editor, Edit shape)
Tools: Modify (drag nodes; Topology keeps neighbours glued), Insert, Delete node, Centre, Draw (adds area to the selected
region), **Cut** (removes area: give it to a neighbour, leave a gap or make a new region), **Create region** (draw / cut a new
one), Fill (gap → region), Merge, **Delete region…**, Rename, add/subtract area from GeoJSON/KML or an OSM relation, forced
adjacency (map.xml Connected/DisconnectedRegions), sea navigation (canals). **Save** checks meshes and refuses a broken save
(nothing half-written); **Volver/Redo** step through saves.

### New region: owner and population
- Routes: draw / **Cut** a new region, **Import GeoJSON** (KML/KMZ too), OSM relation. Each opens the new-region dialog:
  land or sea, name, terrain type, **owner country (+ controller)**, historic countries (default: the source region's), city,
  population table. «➕ New nation…» creates a nation with its capital.
- **Owner**: chosen once. It is stored in the changelog (`pais_por_escenario` / `controlador_por_escenario`) for the scenario
  open in the editor; scenarios using the pack at **Save** get it, and scenarios that get the region later (**Install**,
  **Adapt**, switching the regionpack in the scenario editor) apply the same owner, controller and historic countries. If that
  country does not exist in a scenario, the source region's owner stays and a note says so.
- **Population**: by default the new region takes, from each source region, the same % of people as the % of area cut from
  it (editable per source, in % or people). Population is always *taken* from the sources, never created: a hand-set or
  GeoJSON figure is split over the cut regions by lost area, so the scenario total stays the same (±1). Imports ask the
  population source once, in the import window, not per region.
- **«Take population only from the selected region: X»** (Quitar población solo de la región seleccionada): on by default when
  a region is selected and the drawing cuts it, off for imports. Only X loses inhabitants; other regions the drawing touches
  lose area only. Stored as changelog `poblacion_solo`, honoured by Save, Install, Adapt and «Register in the scenario…».
  Regions the drawing touches without cutting (Cut off) never give population.
- «No quitar población a la región de origen» (don't take population from the source): the new region's people are created
  (hand-set figure or average density).
- A region already in the pack but missing from a scenario: its panel shows **Register in the scenario…**, which proposes the
  changelog owner, controller, source region (the `poblacion_solo` one first), % and historic countries, and moves the cities,
  resources and units inside it.
- Self-check of the arithmetic: `python tools/check_new_region_population.py` → prints `ok`.

## Common errors
| Symptom | Cause | Fix |
|---|---|---|
| *Error creating local game*, log «region ... isn't part of the map» | scenario regions ≠ pack regions | **Adapt**; Validate lists missing/extra |
| `Error loading area map data for map X` | `strMapName` names a pack that is not installed in this game | install / port the pack, or switch the scenario to another pack and Adapt |
| Pack ported by copying the folder: wrong colours or seams | MH1 and Gold textures differ | port with `port_regionpack.py` |
| `ya existe ... (no se sobrescribe)` | target name already used | `--nombre "<other>"` or delete the old copy (ask the user) |
| Sea region red in game, game closes on click | sea with u_flag 0 | `map-format.md`; re-save/Install from the editor |
| Region invisible / unselectable | clockwise triangles | **Install** normalises them; for a project: `python tools/fix_region_types.py <project folder> [--solo-ver] [--mar REGEX] [--terreno N] [--mallas]` (editor closed), then Install |
| Land regions behave as sea (cannot be selected) | `u_type` 0 on land | region panel «Convert to land region…» or `fix_region_types.py` as above |
| New region got another country after Adapt | changelog had no owner for that scenario | the Adapt dialog «Countries of the new regions»; or set it in the scenario editor |

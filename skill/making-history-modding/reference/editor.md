# MHEditor 4.4 (map, scenario, image and 3D model editors)
Start it as in `SKILL.md`: `MHEditor.exe`, or from source `python tools/editor_server.py` → `http://localhost:8765` (map /
regions), `/scenario` (scenario editor), `/imagenes` (images), `/modelos` (3D models, `models.md`). The **MH1 / Gold**
selector at the top picks the game (the «MH1 folder…» / «Gold folder…» entries point to an install the editor did not find).
UI language: Spanish / English / Русский selector (labels below are English, Spanish in parentheses when it helps).

Nothing is written to the game until **Save scenario** / **Install** / a conversion or import. Undo is the regionpack
changelog plus Undo/Redo and Volver/Redo; file backups (`backup\`) only when the editor is started with env `MH_RESPALDOS=1`.
Test against copies: `python tools/editor_server.py --proyecto <tmp>\proyecto --respaldo <tmp>\respaldo --escenarios <tmp>\escen --no-abrir --puerto 8790`
(that server writes its `MHEditor.log` in `<tmp>\escen`).

## Map (region) editor `/`
- **View / ownership** mode: map coloured by owner; click a region → Owner / Controller, **Apply**; «Paint ownership»; **Save scenario**.
- **Edit shape** mode: move nodes, draw, **Cut**, merge, **Create region**, rename, **Delete region…**, add/subtract area from
  GeoJSON/KML or an OSM relation, forced adjacency, sea navigation (canals). **Save** writes the editor project (not the game).
  Details and the new-region dialog (owner, population %, «Take population only from the selected region»): `regionpacks.md`.
- Regionpack selector, **+ New** (fictional world), **Save as…** (copy a pack), **Install** (to the current or a new pack,
  choosing scenarios), **⇄ Convert to Gold/MH1** (scenario and/or pack, written into the other game).
- Indicator next to **Scenario**: «✓ matches the map» or «⚠ missing N / extra M» with **Adapt**.
- **GeoJSON** (File): export .zip (land/sea regions, borders, cities, units, resources, `changelog_comparado.json` = this map vs
  a base by geometry, `naciones.json`) / import outlines and points.
- **Background image**: export/import terrain tiles (rescaled, DXT5 + mipmaps); «Redraw borders» (MH1 / MH2 style).
- **File → Validate the regionpack** (`POST /api/validate`): everything that would block a save at once: broken meshes, empty
  regions, duplicate names, wrong sea u_flag, ownerless regions, scenario/map mismatches. Fix them before **Install**.

## Scenario editor `/scenario` (like ed.exe)
- **Open** a scenario; tabs: Global Data, Nations, Land/Sea Regions, Cities, Producers, Armies, Air Forces, Navies, Alliances,
  Wars, Trade/Aid Flows, Military Access, Players/AI, War / embargo reactions, Colors, Diplomacy, Historic Countries, Events,
  Unit Models, Infrastructure, Unit Templates, Factory Outputs, Research Projects; object sheet or Map on the right.
- **Apply** = in memory; **Save scenario** writes the XML; **Revert** drops unsaved changes. If a changed file is a shared
  ScenarioDefaults file, Save asks: replace the defaults (affects the listed scenarios) or save as a **new scenario** (a mod copy).
  Automatic changes never write shared ScenarioDefaults files: region split/add/remove/rename, country rename and Adapt
  (pack_sync) skip the references in those files and report «AVISO: … archivos compartidos de ScenarioDefaults …». To change
  them, save as a new scenario first and repeat the change on the copy.
- **＋ New scenario**, empty base: the Regionpack list includes packs that exist only in the map editor's project, marked
  «(sin instalar en el juego)». `POST /api/scen/new_scratch` accepts them and answers with a `warning`: the game loads the
  scenario only after **Install** of that pack in the region editor. A pack name that is neither installed nor a project is refused.
- Changing a region's owner moves its block (with cities and producers) between country files. «＋ New» creates nations,
  fleets, air forces, alliances, wars, access, diplomacy, events and copies of units / factory outputs / research.
- **Global Data › Regionpack**: switch the scenario's pack; **Adapt according to the changelog**. **Map compatibility…**
  compares with any pack. **Export to Gold… / Export to MH1…**: `scenario-conversion.md`.
  **⇪ Import from another game…**: MH2, TGW, SWW, HOI4, Pax Historia (`scenario-conversion.md`).
- Flags/icons for new nations go in `UI/art/2D/countries/<Name>` (the image editor `/imagenes` writes flags, icons, titles).

### Validate (the button in the bar) — use it before every save you hand over
`GET /api/scen/validate?name=<scenario>` returns the same list. Each issue has a level (`error` = the game will probably not
load it or will lock; `warning`), a message, and usually the object (click to open it). Checks: owners/controllers exist,
regions in the right country file and present on the map (with renames), ports and fleets, capitals and liberable surrendered
nations, units and templates, alliances and wars, diplomacy symmetry, duplicates, unknown nations named anywhere, load errors
(`load-errors.md`), unit templates / productions / research references and ranges, unit model tables, events and AI
(`events.md`). Fix buttons (all in memory; then **Save scenario**):

| Button | Fixes |
|---|---|
| **Fix all** | every automatic fix at once: capitals, diplomacy (highest value), misspelt nation names, out-of-range values |
| **Assign a capital to all** / «Assign capital: City (Region)» | surrendered nations without a liberable capital |
| Diplomacy: «Highest / Lowest / Average», «Complete the missing ones» | A→B ≠ B→A relations |
| Duplicate choices | a nation created or copied twice: keep one Player / game.xml entry |
| Nation name choices | replace or delete references to a nation that does not exist |
| **Set strPlayer on all actions** | event actions that would lock the turn (`events.md`) |
| Event region choices | an event naming a region the map lacks: replace or remove |
| Remove condition | an event condition that can never hold |
| Landless nation choices | a nation without land in an alliance (counts as surrendered, breaks its alliance's wars): give it its historic regions, or remove it from the alliance |
| Range fixes | relation or value outside its range |

**Validate object** (on any sheet) checks one object and its children, including unapplied edits.
**🩺 The game does not load it…** (in the Validation dialog): **Start recording** the game log, load the scenario in the game,
then **Read the latest log** (`load-errors.md`). **⟳ Refresh** re-reads the scenario and its pack from disk.

## Images `/imagenes` and 3D models `/modelos`
Images: scenario title/button, flags (from file, URL or Wikidata), country and unit icons, lobby portraits, anthems.
Anthems are global (`Modern Europe\system\UI\SoundPack.xml` + `UI\sounds\`), written only by **Install**. File
`sounds/anthem_<name>.wav` (lower case, accents dropped, only `a-z 0-9 space _ -` kept), track `Anthem<letters and digits>`;
a non-ASCII name, or one whose track or WAV (case-insensitive) another country already uses, gets `_<6 hex chars>` added
(`España` → `AnthemEspana_f13d24`, `anthem_espana_f13d24.wav`). Code: `tools/anthems.py` (`track_name`, `wav_rel`, `_names`).
3D models: `models.md`.

# 3D model editor (`/modelos`, menu Editors → 3D models)
Unit models are Gamebryo NIF 10.1.0.0 / 10.2.0.0 files (`.nif`, animations in `.kf`) under
`Modern Europe\system\UI\art\3D\`. The `SpriteLib*.xml` files (DisplayLibraries) name each **Sprite** and its `.nif`/`.kf`;
the `MKDTable*.xml` sprite maps say which sprite each unit template / country uses.
The paths always read `/../Modern Europe/system/ui/art/3D/...`, but the game **looks first inside the scenario folder**
(`scenarios\<Scenario>\ui\art\3D\...`): a scenario overrides a model by shipping a file at the same relative path.

## Open a model
1. Pick the **Scenario** at the top (the game is the one selected in the editors, MH1 or Gold).
2. List «Unit models» (filter; «Only the scenario's own»), click one: viewer (Mesh, Bones, Centre buttons) and an info panel
   (nodes, textures, animations, checks).
3. **Export**: glTF (.glb, with textures, nodes and bones; opens in Blender) or OBJ (.zip).

## Change a texture
1. In **Edit texture** pick the texture, **Export PNG** (or TGA), edit it in an image program at the **same size**.
2. **Import texture (replaces the selected one)…** with the PNG/TGA: the viewer shows it. A different size with the **same
   proportions** is accepted and saved at a power-of-two size (the message says which); other proportions are refused with
   both sizes in the message.
3. **Save to scenario and link** (Guardar en el escenario y vincular). The `*-Decal.tga` insignia is set by the game per
   country: don't replace it.

## Import a new model (mesh and bones)
- Formats: `.glb`, `.gltf` (+ its `.bin` and textures), `.obj` (+ `.mtl` and textures), binary `.fbx` (+ textures), `.zip`
  with a .glb/.gltf/.obj and everything it uses, `.nif` (+ its external textures), `.blend` (needs Blender installed: env
  `MH_BLENDER`, PATH, Program Files or Steam). Not supported: ASCII FBX, KTX2/Basis textures (fall back to material colour),
  FBX skinning. An `.obj` with no `.mtl` and one image uses that image; vertex colours become a palette texture.
- With `.obj`, `.gltf`, `.fbx` or a `.nif` with external textures, **select the model and its side files together**
  (Ctrl+click): `.mtl`, `.bin`, textures. A `.nif` texture named with a full path (`C:\Users\...\body.dds`) is matched by
  its bare name. Files the
  model names but you did not select are listed («Sin elegir junto al modelo: …») and import without texture. Names are
  matched case-insensitively.
- The **selected model is the template**: its nodes (Turret, AnimNull…), animations (.kf) and the shapes in **Keep**
  (default `NationLogo, Frame, Wake, Shadow`) stay. Imported meshes named like a template node (or children of it in the glTF)
  go under that node; skinned meshes bind to bones of the same name; the rest go under **Default node** (e.g. `Hull`).
- **.nif axes**: «like Making History (Y up)» or «Z up, front +Y (Blender)». **Same size as the template model** (on by
  default) scales it to the template.
- **Preview**, then **Save to scenario and link**.

## What «Save to scenario and link» writes
- `scenarios\<Scenario>\ui\art\3D\Custom\<stem>.nif` (+ `<stem>.kf` if the template has its own). `<stem>` is the Sprite
  name in ASCII: accents dropped, every other character outside letters, digits, `-`, `_` and space replaced by `_`, at most
  64 characters (`Señor Tank.2` -> `Senor Tank_2`); if another Sprite's Custom model already uses that stem (ignoring case and
  spaces vs underscores) `_2`, `_3`... is added. The Sprite's `fileName` shows the exact name. Every new or edited
  texture is written next to it as `<stem with spaces as _>_<n>.tga` (uncompressed, power-of-two sides) and the `.nif` names it by **bare file
  name** (no folder: a full path shows pink in game), as the working mods and NifSkope's «Add texture» do. The template's own
  external textures are copied next to it (.png/.jpg converted to .tga); a *different* file with the same name already in
  `Custom\` gets its own name. An existing `.nif`/`.kf`/`.tga` is backed up first in `backup\modelos\<date>\`.
- Verified in MH1 (2026-12-06, test scenario built from `tools/check_models_e2e.py` output): OBJ, FBX and .nif imports (the
  .nif with an external texture under an absolute path) and texture edits all render with their external `.tga`, with the
  country insignia on `NationLogo`; no load errors in the game log.
- The Sprite's `fileName` is pointed to `/../Modern Europe/system/ui/art/3D/Custom/<stem>.nif` and **that SpriteLib file is
  saved** in the same click (only that one; other pending SpriteLib edits, e.g. a 3D scale, wait for their own Save).
  **Save SpriteLib** in «Link to the unit» is only for such leftovers.
- **DisplayLibraries**: a scenario without its own `SpriteLib*.xml` first gets a copy of the current game's sprite
  libraries and sprite maps in `scenarios\<Scenario>\DisplayLibraries\` (`SpriteLibraries.xml`, `SpriteMaps.xml` and the
  files they include), and `scenario.xml` gets empty `strSpriteLibName` / `strSpriteMapName` (backed up first when backups are
  on), so the game uses the scenario's copy. If the scenario has its own library but not that Sprite (e.g. an MH1-made
  library played in Gold), the game's Sprite is added to it.
- Infantry share the game's `Infantry.kf`: their animations keep pointing to it (saving again repairs units that 4.0 pointed
  to a `.kf` that was never written).

## MH1 vs Gold
- The model editor reads and writes for the game selected in the editors; the copied DisplayLibraries come from that game.
  Gold's sprite maps differ from MH1's (MKDKeySet, MKDTable, MKDTableCountryAliasesAir, MKDTableTemplateAliases*), so a scenario
  converted between games gets its sprite tables merged by `convert_scenario.py`, and missing sprites copied.
- New textures keep the **texture signature** of the original (embedded NiPixelData «Old Fast Compare»): with another
  signature the game (seen in MH1) paints the unit in player colours. The editor keeps it; hand-made NIFs must too.
- Land unit templates of the scenario need entries in three tables: `MKDTableUnitTemplatesLand.xml` (map model),
  `MKDTableUnitTemplatesLandCombat.xml` (combat model) and `MKDTableUnitTemplatesLandDecals.xml` (flag base). **Validate** warns
  when one is missing or points to a Sprite that does not exist.

## NIF facts (what the game loads)
- Engine: Gamebryo 1.2 (`NiMain12VC71.dll`). It reads up to **10.2.0.0**; anything newer is refused. Official art: 488
  files 10.2.0.0 (all `.kf`), 125 + 9 Effects 10.1.0.0, `Cube.nif` 10.0.1.0. User Version 0. Gold = same art (+~10 files).
- Header at these versions: no Endian byte, no User Version 2, no string table (inline strings), no block sizes;
  `Block Types[]` + `Block Type Index[]`; footer `Roots = [0]`. 10.0.1.0–10.1.0.106 put a uint32 0 before each block.
- Blocks used: `NiNode`, `NiTriShape`/`NiTriShapeData` (`NiTriStrips` only on infantry); on every model
  `NiMaterialProperty`, `NiTexturingProperty`, `NiVertexColorProperty`, `NiShadeProperty`, `NiZBufferProperty`,
  `NiSpecularProperty`, `NiAmbientLight`; some `NiAlphaProperty` (Flags **237**, threshold 0; not NifSkope's default
  4844) and `NiStencilProperty` (double-sided). Skin: `NiSkinInstance/NiSkinData/NiSkinPartition`, **4 bones per
  partition, 4 weights per vertex**. Animation: `NiMultiTargetTransformController`, `NiTransformController`,
  `NiVisController` (firing frames), `.kf` = `NiControllerSequence` + `NiTextKeyExtraData`.
- Tank tree: `SceneNode > Tank > Tank NonAccum > AnimNull (scale 6.5) > Turret > Turret_Pivot > NationLogo / Firing >
  Frame0..4`. The `.kf` animates nodes **by name**; `Frame*` flags 23 (bit 0 = hidden until shown). `NationLogo` carries
  the embedded `<Country>-Decal.tga`, swapped by the game per country (by name; the file need not exist).
- Official models were exported from Maya 4/5 with the Gamebryo exporter (`NiStringExtraData "Scene Name and Version"`
  names `X:/Winston_Models/....mb`). All 1476 official textures are **embedded** (`NiPixelData`, uncompressed RGB/RGBA,
  1 mip): no loose `.tga`/`.dds` in `UI\art\3D`.
- Embedded texture signature (`NiPixelData` «Old Fast Compare»): vehicles `8108822000081018` (32 bpp) / `6008820000081000`
  (24 bpp); infantry, flags, halos `8108822000410c00` / `6008820000410000`. Keep the template's. NifSkope's Embed always
  writes the `...41...` pair with RGBA32 + full mips, so don't embed with NifSkope on a vehicle.
- `tools/nif.py` (with `tools/data/nif.xml`) parses all unit models; it fails on the 9 particle `Effects\*.nif`.
- TGW / SWW use `.nst` + `.dds` (Sandstone), not NIF: `tools/tgw_units.py` / `nst_model.py` port them (embedded textures).

## Texture rules (game)
1. External texture = `NiSourceTexture` with `Use External 1`, `File Name` = **bare file name**, file **next to the
   `.nif`**. Case doesn't matter. A full path still works only because the game falls back to the bare name in the
   NIF's folder; a name with no file there shows the unit **pink / flat colour** (forum fix: «delete all the path except
   the name»).
2. Formats that work: `.tga` 24/32 bpp (RLE too), `.dds` DXT1/DXT3. Power-of-two sides (128/256 typical, up to 1024,
   non-square 256×512 seen). Ship the exact name referenced: an extension swap (`.jpg` ref, `.tga` file) is unverified.
3. With several texturing properties on a shape the game uses the **first**; leftover slots from imports are harmless.
4. Embedded textures must keep the template's signature (above), or MH1 paints the unit in player colours.
5. Never write external textures outside the scenario's `ui\art\3D\...`, and never drop `ui\art\3D` images when copying
   or converting a scenario (`convert_scenario.py` keeps them).

## How modders made their models (Deadlock, Darkest Hour, 1836, The Modern World)
- Every working mod model is an **official NIF edited in NifSkope**: it keeps the official «Scene Name» string, version
  10.2.0.0/10.1.0.0, the node tree, `NationLogo`, `Frame*` muzzle flashes and `NiTextKeyExtraData`. No mod re-exported from
  Maya/Max and no mod made new animations: the `.kf` is the template's, copied under the new name.
- Patterns (counts Deadlock / DH / 1836 / TMW / TMW Reloaded): **A. texture swap** (body texture switched from embedded to
  external file) 32/16/11/15/16; **B. body mesh replaced** inside an official model, other shapes kept, external texture
  96/44/37/0/132; **C. all shapes new** inside an official node tree 0/5/11/0/12; plus official NIFs copied under another
  name.
- Mesh sources: NifSkope **File › Import › 3DS / OBJ** into a selected node (marks: 10-character shape names, `<node>:<n>`
  names, 8.3 uppercase textures like `MARKVIII.TGA`, Blender names `Cube.005`). Meshes came from Civilization IV
  (Deadlock's A7V/Saint-Chamond: the 20.0.0.4 Civ4 files ship unused; their meshes were grafted into `EHeavy-Tank.nif` /
  `EMedium-Tank.nif`), game rips (3D Ripper DX → OBJ → Blender), 3ds Max / Deep Exploration, and recombined official
  models (Zeppelin = `Light-Bomber_UK` + new hull; modern tanks = official Japanese/USA tanks + new body).
- Textures: always external `.tga`/`.dds` next to the NIF; no mod embedded a new image.
- Known breakages: TMW in Gold ships the NIFs without its 15 `.tga` (untextured); Deadlock in MH1 points 7 Sprites to
  Gold-only NIFs (`Partisan-Infantry*`, `Early-Cruiser*`, `Early-Submarine-Submerged*`: invisible in MH1); 1836's new ships
  texture `NationLogo` with the hull image (no insignia).

## NifSkope workflow (when the editor is not enough)
NifSkope 2.0 opens MH files through `nif.xml`. To make a model by hand:
1. Copy an official `.nif` of the same kind (tank, plane, ship, infantry) as the template, at 10.2.0.0. Never start from
   a 20.x file (Civ4, Oblivion): MH can't load it; use it only as a mesh source (the editor imports it).
2. Body mesh: select the body's parent `NiNode` › **File › Import › OBJ** (no axis or scale conversion; quads split,
   faces > 4 sides refused, no alpha, skin or vertex colours). **Block › Remove Branch** on the old body shape. Keep node
   names (`Turret`, `Frame0`…) since the `.kf` finds them by name.
3. Scale with the node's `Scale` (Transform › Edit) or **Transform › Apply**; don't scale nodes the `.kf` animates.
   After Scale Vertices run **Mesh › Update Center/Radius**.
4. Texture: on the shape's `NiSourceTexture` use **Texture › Choose** or type the `File Name`; then strip it to the bare
   name and put the `.tga`/`.dds` next to the `.nif`. Don't touch `*-Decal.tga`. Transparent parts: **Node › Attach
   Property** `NiAlphaProperty` Flags 237.
5. Skinned meshes: **Mesh › Make Skin Partition** with 4 bones per partition, 4 per vertex (default dialog is 18/4).
6. Copy/Paste Branch only between files of the same version (10.1 ↔ 10.2 differ in skin fields). On save NifSkope makes
   every unlinked block a root: remove orphans with Remove Branch so `Roots` stays `[0]`.
7. Save, copy the template's `.kf` under the new name, then register it (below).

## Register a model in a scenario
All mods do this: ship the game's whole `DisplayLibraries` in `scenarios\<S>\DisplayLibraries\` and set
`strSpriteLibName=""` and `strSpriteMapName=""` in `scenario.xml` (the editor does it on first save). Then one of:
1. **Same-path override**: put the `.nif` at the official relative path under `scenarios\<S>\ui\art\3D\...`; no XML
   change (1836, most of TMW Reloaded).
2. **Repoint a Sprite**: change the Sprite's `fileName` in the scenario's `SpriteLib*.xml` (what the editor writes:
   `/../Modern Europe/system/ui/art/3D/Custom/<stem>.nif`; Deadlock repoints 115 Sprites).
3. **New Sprite** + entries in `MKDTableUnitTemplatesLand.xml`, `...LandCombat.xml`, `...LandDecals.xml`,
   `MKDTableTemplateAliasesLand.xml`, `MKDKeySet.xml` as needed (Deadlock lancers, DH «Modern *»).

## Check the result
1. The info panel and **Validate** (scenario editor) show no model warnings.
2. The files exist: `scenarios\<Scenario>\ui\art\3D\Custom\<stem>.nif` and the textures next to it; the scenario's
   `DisplayLibraries\SpriteLib*.xml` points the Sprite to `.../Custom/<stem>.nif` (read the stem from that `fileName`).
3. Reopen the editor (or reload the model list): the model still shows the new texture/mesh.
4. `python tools/check_models_e2e.py [--game gold --port 8792]` runs the whole list/preview/import/save/reopen cycle on a
   scratch copy and checks each saved `.nif` structurally.
5. Headless load: `event_ingame_test.py` on the scenario (1 turn) must end with exit 0; it loads the sprite tables but
   draws nothing, so it can't show textures.
6. Start the scenario in the game (`steam://rungameid/6250` MH1 / `371190` Gold; for Gold convert first with
   `convert_scenario.py`) on a unit that exists at turn 1, and look at it on the map and in combat. The game log must show
   the art path redirected to `scenarios/<S>/ui/art/` and no «Unable to load .nif», «Failed to load texture», `mia.bmp`
   or MrPink. Verified 2026-12-06 in MH1 and Gold: an OBJ+MTL+PNG import and a texture swap of «German Light Tanks»
   both render textured.

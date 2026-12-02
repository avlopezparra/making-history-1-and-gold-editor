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
- Formats: `.glb`, `.gltf` (+ its `.bin` and textures), `.obj` (+ `.mtl` and textures), `.zip` with a .glb/.gltf/.obj and
  everything it uses, `.nif`, `.blend` (needs Blender installed: env `MH_BLENDER`, PATH, Program Files or Steam).
- With `.obj` or `.gltf`, **select the model and its side files together** (Ctrl+click): `.mtl`, `.bin`, textures. Files the
  model names but you did not select are listed («Sin elegir junto al modelo: …») and import without texture. Names are
  matched case-insensitively.
- The **selected model is the template**: its nodes (Turret, AnimNull…), animations (.kf) and the shapes in **Keep**
  (default `NationLogo, Frame, Wake, Shadow`) stay. Imported meshes named like a template node (or children of it in the glTF)
  go under that node; skinned meshes bind to bones of the same name; the rest go under **Default node** (e.g. `Hull`).
- **.nif axes**: «like Making History (Y up)» or «Z up, front +Y (Blender)». **Same size as the template model** (on by
  default) scales it to the template.
- **Preview**, then **Save to scenario and link**.

## What «Save to scenario and link» writes
- `scenarios\<Scenario>\ui\art\3D\Custom\<Sprite>.nif` (+ `<Sprite>.kf` if the template has its own). External texture files
  of the model are copied next to it; if `Custom\` already has a *different* file with that name, that texture is embedded
  in the `.nif` instead. An existing `.nif`/`.kf` is backed up first in `backup\modelos\<date>\`.
- The Sprite's `fileName` is pointed to `/../Modern Europe/system/ui/art/3D/Custom/<Sprite>.nif` and **that SpriteLib file is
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

## Check the result
1. The info panel and **Validate** (scenario editor) show no model warnings.
2. The files exist: `scenarios\<Scenario>\ui\art\3D\Custom\<Sprite>.nif` and the textures next to it; the scenario's
   `DisplayLibraries\SpriteLib*.xml` points the Sprite to `.../Custom/<Sprite>.nif`.
3. Reopen the editor (or reload the model list): the model still shows the new texture/mesh.
4. Start the scenario in the game (`steam://rungameid/6250` MH1 / `371190` Gold) and look at the unit on the map and in combat.

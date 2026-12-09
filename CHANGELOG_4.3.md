# Making History 1 & Gold Editor 4.3

- **3D models tested in the game.** A mesh imported with its own texture and a texture swap of an official unit, both saved by the model editor, show with their textures on units that exist at the start, in MH1 and in Gold (after converting the scenario with the editor).
- **Fixed: imported models lost their textures** (reported on Discord). New or imported textures are now written as `<Sprite>_<n>.tga` next to the saved `.nif` in `ui\art\3D\Custom\` and named by file name only, the way the game and NifSkope expect. The preview and a reopened model show them.
- 3D models: importing a `.nif` reads its external textures from the files you choose with it (even when the `.nif` names a full path from another PC) and warns about the ones that are missing.
- 3D models: `.png`/`.jpg` textures are converted to `.tga` when saved, since the game reads `.tga` and `.dds`.
- 3D models: new import format **FBX** (binary `.fbx`, with its textures).
- 3D models: an `.obj` with a single image and no `.mtl` uses that image; glTF «specular-glossiness» materials and textures stored in glTF extensions are read; models with vertex colours only get a texture with those colours.
- 3D models: new textures keep the template's own texture signature (infantry and flags use theirs), so the unit is not painted in player colours.
- 3D models: while an import preview is not saved, texture editing is blocked, so the preview and the saved model can't mix.
- 3D models: a model is marked «own texture» only when a file in the scenario actually replaces one of its external textures. Official textures are inside the `.nif`, so a loose `.tga` next to them changes nothing.
- **Fixed:** converting a scenario between MH1 and Gold without images also dropped the textures of its 3D models (`ui\art\3D`). They are now kept.
- **Fixed:** «Save as new scenario» could leave a copy that does not load («Failed to open file …/sharedData.xml») when the editor could not find a shared data file: that reference now keeps its original path instead of pointing inside the new folder.
- The guide for AI assistants (`LLM_GUIDE\reference\models.md`) now explains how the official and mod models were made (NifSkope, NIF 10.1/10.2), the texture rules, how to register a model and how to check it in the game.

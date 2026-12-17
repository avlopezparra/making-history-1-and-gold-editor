# MHEditor user guide (Making History 1 & Gold Editor 4.4)

How to use the editor to make and change scenarios, maps (regionpacks), images and 3D unit models for
**Making History: The Calm and The Storm (MH1)** and **Making History Gold**. Written for players and modders.

- Spanish version: [GUIA_DE_USO.md](GUIA_DE_USO.md).
- Button names below are the ones the editor shows in English. The Spanish label is in parentheses the first time a
  button appears, so you can follow the guide with the Spanish interface too.
- If you use an AI assistant (Claude Code, Codex, ChatGPT…), give it the LLM guide instead: see [section 5](#5-more-help).

## Contents
1. [Install and start](#1-install-and-start)
2. [Tour of the editors](#2-tour-of-the-editors)
3. [Common tasks](#3-common-tasks)
4. [Troubleshooting and FAQ](#4-troubleshooting-and-faq)
5. [More help](#5-more-help)

---

## 1. Install and start

### What you need
- Windows 10 or 11, 64-bit. The editor window uses Microsoft WebView2, which Windows 11 already includes.
- MH1 and/or Gold installed (Steam or the Muzzy Lane installer). The editor ships no game files.
- Internet:
  - The map (map editor, and the **Map** tab of the scenario editor) and the 3D model viewer load their drawing
    libraries from the internet (unpkg.com). Without a connection they stay blank.
  - Also for: checking for updates, OpenStreetMap outlines, flags from a URL or Wikidata, and the Pax Historia importer.

### Download and first start
1. Open the [Releases page](https://github.com/avlopezparra/making-history-1-and-gold-editor/releases/) and download
   **MHEditor.&lt;version&gt;.zip** (for example `MHEditor.4.4.zip`).
2. Unzip it into a normal folder (not inside the game folder).
3. Run `MHEditor\MHEditor.exe`. Loading the map takes a few seconds; then the **Map (regions)** editor appears.

### Finding the game
The editor looks for MH1 and Gold by itself: every Steam library, the game's registry entries, the Muzzy Lane installer
folders and the usual folders on every drive. A folder counts only if it contains `Modern Europe\system\scenarios`.

If a game is not found, its entry in the **Game** (Juego) selector shows «(not installed)». Choose **MH1 folder…**
(Carpeta de MH1…) or **Gold folder…** (Carpeta de Gold…) in the same selector and type the folder that contains
`Modern Europe`. The editor remembers it.

### Choosing the game and the language
- **Game** selector (View group of the map editor, top left of the scenario editor): MH1 or Gold. Each game has its own
  map projects and scenarios. If the scenario editor has unsaved changes, the editor asks you to save them or
  **Discard and switch** (Descartar y cambiar) first.
- Language selector: Español / English / Русский. In the map editor it is in the **View** (Ver) group of the bar; in the other pages,
  at the right end of the bar. The page reloads in that language. The menu bar of the window changes language the next
  time you start MHEditor.
- The button next to the language selector switches between light and dark theme.

### Words used in this guide
- **Regionpack**: a map. The region shapes, terrain background and minimap that one or more scenarios share. It lives in
  the game's `DisplayLibraries\Maps\<name>\`; the scenario only names which regionpack it uses.
- **World**: the game's original regionpack. Every official scenario uses it.
- **Editor project**: the editor's working copy of a regionpack (folders `editor_proyecto…` in the data folder). Shape
  changes go there first; **Install** copies them into the game.
- **Owner / Controller**: who a region belongs to / who holds it now. They differ when a region is occupied in a war.
- **Historic Countries**: the nations that consider a region theirs and may want it back.
- **ScenarioDefaults**: the game's shared data files (unit templates, research, factories, events…) that many scenarios
  read instead of having their own copy.
- **strPlayer**: the field of an event action that names the country doing it (declaring war, an embargo…).
- **Sprite**: the game's entry that links a unit to its 3D model (a `.nif` file). The lists of sprites are the
  *sprite tables* or *SpriteLib*.
- **IPUs**: industrial production units, the capacity of a city's factories.
- **Nodes**: the points of a region's outline.
- **Internal name**: the scenario's own name inside its `scenario.xml`. The editor sets it to the folder name when it
  creates or copies a scenario.

### Where files go
| What | Where |
|---|---|
| Scenarios | `<game>\Modern Europe\system\scenarios\<scenario>\` |
| Regionpacks (maps) | `<game>\Modern Europe\system\DisplayLibraries\Maps\<regionpack>\` |
| Flags and roundels you import | `<scenario>\ui\art\2D\countries\<nation>\` |
| 3D models you save | `<scenario>\ui\art\3D\Custom\` |
| Editor data: map projects (`editor_proyecto…`), conversion reports (`backup\conversiones\`), game logs (`logs\`), `MHEditor.log` (a test server started with `--escenarios` writes it in that folder) | the editor data folder: next to `MHEditor.exe` if those folders are already there, otherwise `Documents\MHEditor`. Menu **Help › Data folder** (Ayuda › Carpeta de datos) opens it |

### How saving works (read this first)
| You changed | Press | What is written |
|---|---|---|
| Scenario data: nations, owners, cities, units, events… (in either editor) | **Save scenario** (Guardar escenario) | the scenario's files in the game folder |
| Region shapes, background, borders (map editor) | **Save** (Guardar), then **Install** (Instalar) | **Save** writes only the editor project. The game sees nothing until **Install** |

If you reshape a region, press **Save** and start the game, you will see the old map: you still have to **Install**.

Some actions write into the game folder straight away:
- A map **Save** that adds or deletes regions, and a merge of regions (which saves by itself, without **Save**), also
  write those regions into every scenario that uses this regionpack (option **Register new regions in the regionpack's
  scenarios** (Registrar regiones nuevas en los escenarios del regionpack) in **Options**). Until you **Install**, the
  game will not load those scenarios. The editor asks **Install now** (Instalar ahora) or **Later** (Más tarde), and next
  to **Scenario** shows a red «⚠ the game will not load it: N region(s) not installed yet» with an **Install** button.
- **Save as…** (Guardar como…), **+ New** (+ Nuevo) scenario, converting, importing, and writing images or 3D models.
- Anthems are different: in **♪ Anthems…** (♪ Himnos…), **Import audio** (Importar audio) only prepares the anthem; it
  reaches the game when you press **Install** (Instalar) in that same window.

### Backups and working on copies
By default the editor keeps no extra copies of your files. The one exception is anthems: their **Install** first copies
the sound files it changes to `backup\himnos\` (`backup\gold\himnos\` for Gold) in the data folder. What protects you:
- Map editor, **History** (Historial) group: **Undo** / **Redo** (Deshacer / Rehacer, Ctrl+Z / Ctrl+Y) undo your edits
  since the last **Save**.
- Map editor, **File** (Archivo) group: **Back** (Volver) returns to the state before the last **Save**, and the **Redo**
  next to it re-applies a save you went back from. They need the **History** box in the same group ticked (it is by
  default). This history is deleted every time the editor starts: after a restart you cannot go back to earlier saves.
- Every regionpack keeps a changelog of all its changes.
- Scenario editor: **Revert** (Revertir) drops all unsaved changes.
- Conversions and ports never overwrite: they refuse a name that already exists.

Advice:
- To make a variant of a scenario, don't copy its folder by hand inside `scenarios\` (two scenarios with the same internal
  name show up as one in the game menu). Use **＋ New scenario** (＋ Nuevo escenario) › **Based on** (Basado en) «copy of
  X» (see
  [Open or create a scenario](#open-or-create-a-scenario)): it gives the copy its own name.
- Before big changes, you can also copy the scenario (or regionpack) folder to a place **outside** the game folder.
- To try map changes without touching the original regionpack (above all `World`), make a copy of the regionpack
  **before** you edit, as in [Your first map change](#your-first-map-change). **File › Save as…** copies the pack **as
  installed** into the game's `Maps` folder (default name `<pack>_respaldo_<date>`). Saved changes you have not
  installed go too only if you tick **Also copy the editor project (to keep editing the copy)** (Copiar también el
  proyecto del editor (para seguir editando la copia)). Unsaved edits never go, and the editor stays on the original:
  choosing the copy in **Regionpack** discards them.
- To make the editor also save the original files before it overwrites them: open a command prompt in the `MHEditor`
  folder and run `set MH_RESPALDOS=1` and then `MHEditor.exe`. The copies go to `backup\` (`backup\gold\` for Gold) in the
  data folder.

### Launching the game
Start the game through Steam (the Steam library, or `steam://rungameid/6250` for MH1 and `steam://rungameid/371190`
for Gold). Started directly, `makehist.exe` fails unless Steam is already running and signed in.

### Updating the editor
The editor checks for a new version once a day (and the **Check for updates** (Buscar actualización) button, on every
page, checks now). To update:
1. Look at **Help › Data folder** first. Your map projects, conversion reports and logs live there; scenarios and
   regionpacks live in the game folder and are not affected.
2. Download the new **MHEditor.&lt;version&gt;.zip** from Releases and unzip it.
   - Data folder is `Documents\MHEditor`: you can delete the old `MHEditor` folder and use the new one.
   - Data folder is inside the old `MHEditor` folder (folders such as `editor_proyecto…` and `backup` next to
     `MHEditor.exe`): unzip the new version over the old folder, or move those folders next to the new `MHEditor.exe`.
     Otherwise the new version starts without your map projects.

### Running from source (optional)
With Python 3.12+: `pip install -r requirements.txt`, then double-click `Region Editor.bat` or `Scenario Editor.bat`
(browser) or `Editor (window).bat` (own window), or run `python tools/mheditor_app.py`. Details are in the repository README.

---

## 2. Tour of the editors

### Moving between editors
- Menu **Editors** (Editores): **Map (regions)** (Mapa (regiones)), **Scenarios** (Escenarios), **Images** (Imágenes),
  **3D models** (Modelos 3D), and **Reload** (Recargar). If there are unsaved changes, it asks before leaving the page.
- Links inside the pages: **Scenarios** and **3D models** in the map editor's File group; **Map editor ↗**,
  **3D models ↗** and **Compare / saved games ↗** in the scenario editor. These open a new window.
- Every editor works on the game chosen in **Game**.
- In the map editor, «View» (Ver) is two things: the **View** button of the **Mode** (Modo) group, and the **View**
  group of the bar (Game, Regionpack, Scenario…). This guide writes **View mode** for the first and **View group** for
  the second.

### Map (regions) editor
The world map of one regionpack, with the owners of one scenario. Pick both in the **View group**: **Regionpack** and
**Scenario** (Escenario). Remember: **Save scenario** for owners, **Save** + **Install** for shapes
([How saving works](#how-saving-works-read-this-first)).

The top bar has these groups:
- **Mode** (Modo): **View** (Ver) to look at the map and change who owns regions; **Edit shape** (Editar forma) to change
  their outlines.
- **Ownership** (Propiedad), in View mode: **Select** (Seleccionar) a region, **Multiple** (Múltiple) to pick several,
  **Paint ownership** (Pintar propiedad) with its **Country** (País) list and **Controller** (Controlador) box,
  **New regions** (Regiones nuevas) highlight, and **Save scenario**.
- **Editing** (Edición) and **Area** (Área), in Edit shape mode: **Select**, **Modify** (Modificar: drag nodes),
  **Insert** (Insertar: add a node next to a side of the selected region), **Delete** (Borrar: a node), **Center**
  (Centro: drag the region's centre, the yellow dot), **Cut** (Recortar), **Create region** (Crear región),
  **Import GeoJSON** (Importar GeoJSON) and **Fit** (Ajuste: how strongly clicks snap to nodes).
- **History**: **Undo**, **Redo**, **Topology** (Topología: a shared node moves in every region that uses it, so no gaps
  or overlaps appear).
- **Background** (Fondo): **Background image** (Imagen de fondo). **Close gaps** (Cerrar huecos) fills small slivers between regions.
- **View**: **Game**, **Regionpack** (📁 opens its folder) and **+ New** (a new empty regionpack), **Scenario** (📁, and
  **+ New** for a new empty scenario on this regionpack), the compatibility indicator (see
  [Adapt](#save-install-and-adapt)), **⟳ Refresh** (⟳ Refrescar: re-read from disk), **⇄ Convert to Gold / MH1**
  (⇄ Convertir a…), **Color** (Colorear) **by region** / **by country**, and the language selector.
- **File**: **GeoJSON**, **Save**, **Discard** (Descartar: drop unsaved changes), **Back**, **History** box, **Redo**,
  **Validate** (Validar), **Restore background** (Restaurar fondo), **Redraw borders** (Redibujar fronteras) with
  **MH1 borders** (Fronteras MH1) / **MH2 borders** (Fronteras MH2: thin, like Making History II), **Save as…** and
  **Install**.

Below the map, **Layers** (Capas) shows the chosen scenario's **Cities** (Ciudades), **Minerals** (Minerales) and
**Military units** (Unidades militares). The right panel shows the clicked region, **Options** (Opciones),
**Unsaved changes** (Cambios sin guardar), **Report** (Informe) and the **Regionpack changelog** (Changelog del regionpack).
Search a region by name in **Search region…** (Buscar región…).

### Scenario editor
It does what the game's own scenario editor (`ed.exe`, in the game folder) does, with more tools. The top bar:
- Files: **Game**, **Open scenario…** (Abrir escenario…), **＋ New scenario** (＋ Nuevo escenario), **⇪ Import from another
  game…** (⇪ Importar desde otro juego…), the **regionpack** selector, **📁 Scenario** (📁 Escenario), **📁 Regionpack**,
  **Save scenario**, **Revert**, **Refresh** (Refrescar), **Validate**.
- Tools: **⚔ Bulk units…** (⚔ Unidades en masa…), **⇄ Regions between scenarios…** (⇄ Regiones entre escenarios…: copy
  regions with their cities, resources and units from another scenario, or export them to a file), **🩺 Game log…**
  (🩺 Registro del juego…), **Map compatibility…** (Compatibilidad con el mapa…), **Export GeoJSON** (Exportar GeoJSON),
  **Import GeoJSON…** (Importar GeoJSON…), **Export to Gold… / Export to MH1…** (Exportar a Gold… / Exportar a MH1…).
- Switches: **Partisans** (uprisings in occupied regions) and **Tilt 3D map** (Inclinar mapa 3D: camera tilt when
  zooming in the game; off = always seen from above).
- **♪ Anthems…**: adds national anthems to the game. Type the **Country** (País: its exact name), choose an audio file,
  **Import audio**, then **Install** in the same window: only **Install** writes them into the game. They are global:
  each plays for the country of that name in every scenario.

Below the bar are the tabs, roughly:
- World and countries: **Global Data** (Datos generales), **Nations** (Naciones), **Surrendered** (Rendidas: nations
  that start the game surrendered, with no land; an event can free them later),
  **Players / AI** (Jugador / IA), **Colors** (Colores), **Ideologies** (Ideologías), **Cultures (ethnic groups)**
  (Culturas (etnias)), **Historic Countries** (Países históricos).
- Map: **Land Regions** (Regiones de tierra), **Sea Regions** (Regiones de mar), **Cities** (Ciudades), **Resources**
  (Recursos), **Terrain types** (Tipos de terreno), **Infrastructure** (Infraestructura).
- Forces: **Armies** (Ejércitos), **Air Forces** (Fuerzas aéreas), **Fleets** (Flotas), **Starting units** (Unidades al
  empezar), **Unit 3D look per country (land)** / **(air)** (Aspecto 3D de unidades por país (tierra) / (aire)) and
  **3D scale (cities and units)** (Escala 3D (ciudades y unidades)).
- Relations: **Alliances** (Alianzas), **Wars** (Guerras), **Trade Flows** (Comercio), **Aid Flows** (Ayudas: aid sent
  between countries), **Military Access** (Acceso militar: who may move troops through whom), **Diplomacy** (Diplomacia),
  **War / embargo reactions** (Reacciones (guerra / embargo)), **Events** (Eventos).
- Rules: **Unit Templates** (Plantillas de unidad), **Factory Outputs** (Producción de fábricas), **Research Projects**
  (Investigación).

How it works:
- The list on the left shows the tab's objects (**Filter…** (Filtrar…) to search). The bar's **＋ New …** button
  creates one and names what it creates: **＋ New nation** (＋ Nueva nación), **＋ New city** (＋ Nueva ciudad),
  **＋ New war** (＋ Nueva guerra)… This guide writes it **＋ New**.
- On the right, **Edit object** (Editar objeto) shows the object's sheet; **Map** (Mapa) shows the map with
  **Layer** (Capa: ownership, historic regions, culture, terrain, ideology, alliances, wars), **Multiple selection**
  (Selección múltiple) and **Move and rotate elements** (Mover y rotar elementos).
- **Apply** (Aplicar) keeps a sheet's changes in memory; **Revert object** (Revertir objeto) drops them;
  **Validate object** (Validar ficha) checks only that object.
- Nothing reaches the game until **Save scenario**. If you changed data that comes from the game's shared
  ScenarioDefaults, Save asks: **Replace the defaults** (Sustituir los defaults: changes the shared files, so every
  scenario listed changes too) or **Save as a new scenario** (Guardar como escenario nuevo: a mod copy with its own
  copy of that data; the original stays untouched).
- Changes the editor makes on its own never write the shared ScenarioDefaults files: splitting, adding, removing or
  renaming a region, renaming a country, and adapting to a regionpack (**Adapt**, Adecuar) leave the lists and references
  inside those files as they are, and the report shows «AVISO: … archivos compartidos de ScenarioDefaults …». To change
  them too, **Save as a new scenario** and repeat the change in the copy.

### Images
Menu **Editors › Images**. Pick the **Scenario**, then a tab: **Title and buttons** (Título y botones: layers of images,
text and fills, **Write to scenario…** (Escribir en el escenario…)), **Flags and roundels** (Banderas y escarapelas:
flag, roundel, leader photo, **Preview** (Vista previa) then **Write files…** (Escribir archivos…)) and **Unit and
product icons** (Iconos de unidades y productos).

### 3D models
Menu **Editors › 3D models**. Pick the **Scenario**; on the left the **Unit models** (Modelos de unidades) list, in the
middle the viewer (**Wireframe** (Malla), **Bones** (Huesos), **Center** (Centrar)), on the right export, texture and
import tools. See [3D models](#3d-models-1).

### Compare / saved games
From the scenario editor, **Compare / saved games ↗** (Comparar / partidas ↗): **Compare and transfer** (Comparar y
traspasar) data between two scenarios, or turn a **Saved game → scenario** (Partida guardada → escenario).

### On every page
**Credits / contact** (Créditos / contacto: version, diagnostic log with **Open log** (Abrir log), links),
**Join Discord** (Únete al Discord), **GameBanana Hub** and **Check for updates** (Buscar actualización; the editor also
checks once a day).

---

## 3. Common tasks

### Your first change, end to end
1. Start MHEditor and make sure **Game** shows the game you will play.
2. Menu **Editors › Scenarios** opens the scenario editor. There, **＋ New scenario** › **Based on** (Basado en):
   «copy of» (copia de) an official scenario › **Name (folder)** (Nombre (carpeta)) and **Display name** (Nombre
   visible) › **Create** (Crear). You now edit a copy; the original stays untouched. The copy uses the same regionpack
   as the original (`World` for the official scenarios), so before you change region shapes, read
   [Your first map change](#your-first-map-change).
3. Menu **Editors › Map (regions)**, **View group** › **Scenario**: choose your new scenario. In **View mode**,
   **Select**, click a region, change its **Owner** (Propietario), **Apply** (Aplicar).
4. **Save scenario**.
5. Start the game through Steam (see [Launching the game](#launching-the-game)). Your scenario is in the game's scenario
   list under its **Display name**. Load it and look at the region.
6. Did it not load? See [Troubleshooting](#4-troubleshooting-and-faq).

### Open or create a scenario
- Open: scenario editor › **Open scenario…** list. The MH1 or Gold icon next to it says which game the scenario's content
  is made for; an MH1 scenario sitting in Gold's folder (or the reverse) needs [converting](#convert-a-scenario-between-mh1-and-gold).
- New: **＋ New scenario** › **Name (folder)**, **Display name**, **Based on** › **Create**. **Based on** offers:
  - «Scenario Template» (chosen by default when the game has it): a whole country's map, ready to divide up.
  - «copy of X» (copia de X), for every scenario: a full copy of X (files, nations, regions) on the same regionpack, with
    the new name. X is not touched. If X has unsaved changes, the editor asks to save or discard them first. This is the
    way to make a variant of a scenario.
  - «empty (no nations)» (vacío (sin naciones)): then also choose its **Regionpack**. You add nations and give them
    regions afterwards. The list also has regionpacks that so far exist only in the map editor's project, marked
    «(sin instalar en el juego)»: you can create the scenario on one, but the game does not load it until you press
    **Install** in the map editor; the editor warns you about this when it creates the scenario.
- In the map editor, **+ New** next to **Scenario** creates an empty scenario on the current regionpack (the same
  warning applies if that regionpack is not installed yet).
- Change the display name, dates and description in **Global Data**.

### Nations, owners, cities and resources
1. **Nations** tab › **＋ New** to create a nation. Its sheet has name, ideology, colour, cultures, starting stockpile,
   flag and AI personality.
2. Region owners, three ways:
   - Map editor: first choose the scenario in **View group** › **Scenario**. Then, in **View mode**, **Select**, click a
     region: **Owner** and **Controller**, **Apply**, then **Save scenario**.
   - Map editor, **Paint ownership**: choose the **Country** and click regions. The **Controller** box is ticked by
     default, so the controller changes too; untick it to change only the owner.
   - Scenario editor, **Map** › **Layer** = **Ownership (nation)** (Propiedad (nación)), pick the nation, with
     **click edits** (clic modifica) ticked, then click regions.
   A region keeps its cities and resources when it changes owner.
3. **Cities** / **Resources** tabs › **＋ New**. Drag them on the map with **Move and rotate elements**
   (click a city or unit, then right-click on the map to make it face that point).
4. **Save scenario**.

### Region population, terrain and infrastructure
- **Land Regions** tab › click the region (or **Filter…** by name). Its sheet has **Owner**, **Controller**, **Terrain**
  (Terreno), **Population** (Población), **Infrastructure (transport)** (Infraestructura (transporte)), **Culture**
  (Cultura) and **Agriculture** (Agricultura). Change them, **Apply**, then **Save scenario**.
- For many regions: **Map** › **Layer** = **Region type (terrain)** (Tipo de región (terreno)) or **Ethnicity (culture)**
  (Etnia (cultura)), pick the value, tick **click edits** and click regions.
- The **Infrastructure** tab is not per region: it holds the game's transportation, fortification and agriculture levels.
  **Niveles…** (Levels…) adds, removes and edits them (numbered from 0), with **Copiar de…** (Copy from…) another
  scenario's levels (for example the 11 of The Modern World Reloaded). If the levels come from the shared ScenarioDefaults
  file, the first save copies that file into the scenario; the original is not touched. A region at a level that does not
  exist stops the game from loading: **Validate** reports it.
- **Turn length (weeks)** (Duración del turno (semanas)) in the scenario sheet: 1 is the original game (7 days per turn),
  2 was tested. Random events still roll once per turn, and «turn N» events fall later in the calendar.

### Wars and alliances at the start
- **Wars** tab › **＋ New war**: one war per **Attacker** (Atacante) and **Defender** (Defensor) pair. If either country
  is in an alliance, also set its **Attacking alliance** (Alianza atacante) or **Defending alliance** (Alianza
  defensora): otherwise the game deletes the war on load (**Validate** warns). **Apply**, then **Save scenario**.
- **Alliances** tab › **＋ New alliance** (＋ Nueva alianza): its **Name** (Nombre) and **Members** (Miembros). **Apply**,
  **Save scenario**.
- **Map** › **Layer** = **Alliances** or **Wars** shows them on the map. A war that should start later is an event:
  see [Events](#events).
- Run **Validate**: an alliance member with no land makes every war of that alliance fail.
- Removing many rows: in **Wars**, **Trade**, **Aid**, **Military access**, **Alliances** and **Diplomacy**, tick the rows
  (or **Seleccionar filtrado** (Select filtered), or **de/hacia país…** (from/to country…) for every row of one country)
  and press **Borrar N** (Delete N). Until **Save scenario**, **Revert** undoes it. Removing an alliance keeps its wars
  between the two countries.

### Units and research
- **Armies**, **Air Forces**, **Fleets** tabs › **＋ New**. For many countries at once: **⚔ Bulk units…** › choose the
  countries and what to create › **Preview** › **Create**. The same window can add the research those units need.
- **Starting units** tab: tick the research projects already completed at the start, **Apply to** (Aplicar a)
  **all countries** (todos los países) or one country, then **Apply**. **Tick those that unlock units** (Marcar las que desbloquean unidades)
  is a quick start.
- The research tree itself (costs, prerequisites, what each project unlocks) is in **Research Projects**; unit stats in
  **Unit Templates**; what factories build in **Factory Outputs**.

### Colours, flags and images
- **Colors** tab: each nation's colour. **Gold palette** / **MH1 palette** (Paleta de Gold / Paleta de MH1) recolours every
  nation like the official scenarios of that game.
- Flag: **Nations** tab › the nation › box **Flag and roundel** (Bandera y escarapela) › **Import flag…**
  (Importar bandera…) or **Import roundel…** (Importar escarapela…). After you confirm, the files are written into the
  scenario's `ui\art\2D\countries\<nation>\`. **Fill in the missing ones** (Completar las que faltan) makes the missing
  flag sizes from the ones the nation has.
- More options (fit, crop, leader photo, comparison with another country): **Images** editor › **Flags and roundels**.
- Scenario title and menu buttons: **Images** editor › **Title and buttons**.

### Playable nations and AI reactions
- Playable nations: **Global Data** tab › open the `ScenarioInfo` entry › **Playable countries (start menu)**
  (Países jugables (menú de inicio)) › tick them › **Apply playable countries** (Aplicar países jugables) › **Save scenario**.
- War and embargo reactions: **War / embargo reactions** tab. Each row reads «if B is attacked, A reacts against the
  aggressor». Choose **Reacts** (Reacciona) and **If** (Si), then set **War on the aggressor** (Guerra contra el agresor)
  and **Embargo on the aggressor** (Embargo al agresor) (0 = never, 100 = almost certain), **Add** (Añadir) or
  **Save change** (Guardar cambio). **also the other way round** (también al revés) adds the mirror rule. Many high values
  chain small wars into world wars.
- AI personality (aggressiveness, posture): the nation's sheet and the **Players / AI** tab.
- **Players / AI** tab › **IA global…** (Global AI…): rules for every nation of the scenario (points to accept peace, the
  relation change on making peace for each stance, the minimum score to propose an alliance), each with a reset to the
  game's value, and the AI lists by stance (read-only). Small changes, then test: bad numbers can stop the AI from ever
  accepting peace. Validate warns when a nation's starting AI lists do not match its stance.
- **Bloque ideológico…** (Ideology bloc…): AI goals for a group of countries. Each member gets the goal «form an
  alliance» with the others (the same one the game's own scenarios use), so its AI proposes defence pacts to them.
  Whether the others accept is up to their AI: in tests (The Politics of Appeasement, bloc Yugoslavia, Romania and
  Bulgaria, MH1 and Gold), sometimes two members allied and sometimes none within a few turns. If you create it again
  with more members, they are added to the goal each one already had (no duplicate). If you pick rivals, it also adds «help in a war» for the other members
  against them, but in tests (Hungary attacking Romania, 22 turns) no member declared war on it. For a sure result create
  the alliance in the «Alliances» tab or use events: «Declarar la guerra» with the condition «Un país está en guerra con
  la alianza de otro», or the forced alliance.

### Events
1. **Events** tab: every event in plain words; click one to see its conditions, effects and choices.
2. **＋ New** › **Template** (Plantilla): **Decision with choices (window with buttons)** (Decisión con elecciones (ventana
   con botones)), change ideology, resource aid, **Trade embargo** (Embargo comercial), **Scheduled war (once; the player
   chooses in a window)** (Guerra programada (una vez; el jugador elige en una ventana)), create or free a country, create
   units, allied state of the same ideology, **War by date (repeats until there is war)** (Guerra por fecha (se repite
   hasta que haya guerra)) or **Protect an ally (if attacked, war or embargo)** (Protección de un aliado (si lo atacan,
   guerra o embargo)).
3. For a decision: **Event country** (País del evento), **Window title** (Título de la ventana), text, and for each choice
   a **Button** (Botón), **Explanation** (Explicación) and **Effect** (Efecto); **＋ Add choice** (＋ Añadir elección) and
   **The AI picks** (La IA elige) which choice, and how often (use 100 %). Extra choices start with the effect **Nothing**
   (Nada). A human who doesn't answer gets the do-nothing choice, as in the official scenarios.
4. War, embargo and lift-embargo effects have a **Who** (Quién) field: the country that acts (it is saved as the action's
   `strPlayer`). Leave it as the event's country or choose another.
   Country lists start on **(choose)** ((elige)): pick one. The editor refuses an effect that would lock the turn and says
   why under **Add** (Añadir): a country acting against itself, units in a region that doesn't exist (fleets may go to a
   sea region), a region that changes hands twice in one choice, or a field that is not a number.
5. **Create**, then **Save scenario**.
6. Run **Validate**. If it lists actions without `strPlayer`, press **Set strPlayer on all actions** (Poner strPlayer en
   todas las acciones): without it the game cannot tell who acts and **the turn gets stuck**. Older scenarios usually need
   this once. Events sent to several countries and with no clear actor stay flagged: set **Who** by hand.

More event options:
- **Choices.** In the creator, **Quitar** (Remove) deletes a choice (one always stays) and **＋ Otro efecto** (＋ Another
  effect) gives one choice several effects. On an existing event's sheet, **Quitar elección** (Remove choice) and
  **＋ Elección** (＋ Choice) do the same. The AI's default moves to a remaining choice, and the editor warns about events
  that still name a removed choice.
- **Repetir** (Repeat): **Una vez** (once, until answered), **Cada turno** (a window every turn), **Cada N turnos**
  (every N turns) or **Silencioso cada turno** (silent every turn: no window, the effect applies every turn while the
  conditions hold). Repeating events are named `…_Repeat`; Validate warns if a repeating event declares war, moves
  regions or frees a country.
- **La suerte decide** (Luck decides), the choice **Tipo** (Type): each row becomes an outcome with a probability; the
  probabilities must add up to 100 and only one outcome happens. The game has no per-choice AI weights (30/30/40), so
  this is how you get random results. The AI picks that choice at 100 %.
- **Después de…** (After…) condition, in **＋ Añadir al evento** (Add to the event): the event fires only after a country
  answered another decision (with a given choice, or any). Only windows leave a record: a silent event cannot start a
  chain. For «N turns later», add a turn condition too.
- **Paz (ofrecer o forzar)** (Peace, offer or force), optionally ceding conquered regions. It only happens while the two
  countries are at war; the editor adds that check, and the game's own separate/alliance peace rule.
- **Pedir la paz en todas sus guerras** (Ask for peace in all its wars) offers peace in each of the country's wars (with
  no alliance, to each enemy; in an alliance, a separate peace in each war), and each enemy may refuse. When a peace is
  signed or an alliance changes, the game rebuilds that alliance's wars and the other pending offers fail: to end them all,
  set **Repetir: Cada turno** (Repeat: Every turn) and the condition **Un país está en alguna guerra** (A country is in
  some war) with the event's country.
- **Units** can appear in several regions at once (Ctrl/Shift + click); **Amount** is per region.
- **Aggression** goes from 0 to 30 (the game's range). Expansionist changes the AI's diplomacy lists, not whom it
  attacks: for a sure attack add the AI goal «Conquer country» or a «Declare war» effect.
- **Resources** default to 1000, and the line under the field shows the receiver's starting stock (a large country
  spends hundreds per turn). A donor no longer loses resources: the game cannot check its stock.
- **Investigación (puntos o completar)** (Research, points or complete): **Completar** finishes the project (a game debug
  action; Validate warns).
- **Ofrecer alianza (el otro decide)** (Offer an alliance) is a proposal the other country may refuse. Tick **Alianza
  forzada (experimental: el otro no decide)** (Forced alliance) to ally them with no answer. It uses a game debug action
  (Validate warns); in our tests the alliance held 21 turns on MH1 and on Gold. If the **Propone** (proposing) country is
  already in an alliance, nothing happens.
- **Crear o liberar un país** (Create or free a country): by default the grantor is whoever holds the new country's
  historic capital. The game always allies the freed country with its grantor and gives it the grantor's ideology.
- Template **Independencia en el turno N** (Independence on turn N): from that turn, whoever holds the historic capital
  frees the country. **sin alianza** (no alliance) cancels the alliance in the next turns, only if the grantor had no
  other allies; the AI may ally again. On Gold, **nadie** (nobody) creates the country with no grantor.
- Template **Al borde de la derrota** (Near defeat): a copy of the game's USSR crisis window for any country. On a
  nation's sheet, **Crisis al perder la patria** (Crisis on losing the homeland) adds it to the game's own lost-homeland
  crisis (ask for peace or fight on). Countries in the game's shared list cannot be removed there. Once its conditions
  hold, the near-defeat window has a 25 % chance each turn, as in the original. The crisis opens when the country loses
  control of its whole homeland in a war and still holds another region, such as a colony; handing regions over does not
  count. If the game's list names a country your scenario lacks (The Politics of Appeasement has no «Spain»), the game
  ignores the whole list: the sheet then shows the box unticked, and ticking it puts the nation on a list that works.

What the game cannot do (no editor option can change it): choices with their own AI weights; liberating a country without
the alliance and the ideology copy; changing a region's culture during the game; creating a country with no grantor on
MH1; AI rules tied to an ideology.

### Your first map change
Shape changes belong to the regionpack, and every scenario on that regionpack shares them. Official scenarios, and
copies of them, use `World`. So, before you draw, cut, merge or delete anything, give your scenario its own copy of the
regionpack:
1. Map editor, **View group**: **Regionpack** shows the pack you would edit, and **Scenario** your scenario.
2. **File › Save as…** › **Name of the copy** (Nombre de la copia) › in **Scenarios that switch to the copy** (Escenarios
   que pasan a usar la copia) tick **your** scenario (unticked scenarios stay on the original) › **Create copy** (Crear
   copia).
3. Choose the copy in **Regionpack**, and your scenario in **Scenario**.
4. Now edit (the tasks below), **Save**, **Install**. The first **Install** asks where: keep **In the current regionpack
   «X»** (En el regionpack actual «X»), which is now your copy.

Do it **before** you edit. If you save while `World` is selected, the editor asks first: **Save as…** (makes the copy, but
your unsaved edits stay behind on `World` and choosing the copy discards them), **Save to World anyway** (Guardar en
World igualmente) or **Don't save** (No guardar). If you already have edits there, the safe way is **Don't save**,
**Discard**, make the copy as above and redo them. **Save to World anyway** changes `World` in the editor project, and
a save that adds or deletes regions also rewrites every scenario in the game folder that uses `World`.

### Map: select regions and change their shape
- **View mode** › **Select** and click a region: its panel shows owner, neighbours, **Rename region…** (Renombrar región…),
  **Turn into a land region…** (Convertir en región de tierra…) / **Turn into a sea region** (Convertir en región de mar),
  **Export to another regionpack…** (Exportar a otro regionpack…) and, under **{ } Advanced** (Avanzado), add or subtract
  area from a GeoJSON or an OSM relation.
- **Edit shape** › **Modify**: drag nodes; drag an edge to create a node; Alt+click or right-click a node to delete it.
  Keep **Topology** on so neighbours follow.
- Press **Save** to keep shape changes in the editor project, then **Install** to put them in the game (see
  [Save, Install and Adapt](#save-install-and-adapt)).

### Draw a new region
1. **Edit shape**. If the new region comes out of one region, select that region first.
2. **Create region**. Click on a border and move the mouse: the line follows the border. Click inside to add nodes.
   **Enter** or a click on the first point finishes (the small bar **Draw / Cut** (Dibujar / Cortar) has undo, redo, **Finish** (Terminar)
   and ✕). With **Cut** ticked, the area is taken from the regions it covers; without it, only sea and empty space is used.
3. The **New region** (Nueva región) window opens:
   - **The new region is:** (La región nueva es:) **Land** (Terrestre) or **Maritime** (Marítima), and its **Name** (Nombre).
   - **Owner** (or **➕ New nation…** (➕ Nación nueva…) to create a nation with its capital) and **Controller**.
   - **Region type** (Tipo de región), optionally **Create a city in the new region** (Crear una ciudad en la región
     nueva), and **Historic Countries** (Países históricos; by default those of the region it comes from).
   - **Population** (Población): by default the new region takes from each source region the same % of people as the % of area cut
     from it. You can change it per source. **Take population only from the selected region: X** (Quitar población solo de
     la región seleccionada) is on when you had X selected: only X loses inhabitants; other regions the drawing touches
     lose area but no people. The scenario's total population stays the same.
4. **OK** (Aceptar), then **Save**. The region is written at once into the scenarios that use this regionpack (option
   **Register new regions in the regionpack's scenarios** in **Options**). Its cities, resources and units inside move to it.
5. **Install** (or **Install now** when the editor asks). Until then the game will not load those scenarios.

### Cut, merge, delete, rename
- **Cut**: draw over a region; **What to do with the cut area?** (¿Qué hacer con lo recortado?): **Cut from** (Recortar de)
  which region, then join it to a neighbouring land region or sea, **Leave it empty (a gap)** (Dejarlo vacío (hueco)), or
  create a new land or sea region from that part.
- **Merge**: **View mode** › **Multiple** (Múltiple), choose the regions, **Merge into** (Unificar en) the one that
  stays, **Merge…** (Unificar…), confirm. The others disappear from the regionpack and its scenarios; their area,
  cities, people and units go to it. A merge is saved at once (there is nothing to **Save**, and `World` gets no
  question first: merge only on your own copy). Then **Install**.
- **Delete region…** (Eliminar región…), in Edit shape mode: choose where its area goes (neighbour, sea, shared between
  neighbours, or a gap), **Delete**. It happens when you **Save**; then **Install**, as for a new region.
- **Rename region…**: renames it in the regionpack and in the scenarios that use it. On a region that had no own text ID
  (sidName), the editor first fixes the game's default one, so its visible name survives the rename.

### Import GeoJSON and OpenStreetMap
- Quick: **Edit shape** › **Import GeoJSON**: each outline becomes a new region; the editor asks name, country, type and population.
- Full: **File › GeoJSON** › **Import** (Importar) › **Choose files…** (Elegir archivos…: `.geojson`, `.json`, `.kml`,
  `.kmz`; regions and points such as cities and units) or **Or an OpenStreetMap relation:** (O una relación de
  OpenStreetMap:, its number or link) › **Download its outline** (Descargar su contorno). Then choose **Import the
  shapes as new regions** (Importar las formas como regiones nuevas), the **Population of the new regions** (Población de
  las regiones nuevas: from the area taken, or from the GeoJSON), the **Owner nation** (Nación dueña), whether to
  **Replace the existing regions** (Reemplazar las regiones existentes), and **Import**. **Reference only** (Solo como
  referencia) draws it as a guide.
- OSM country borders include territorial waters: untick **May take area from regions of the opposite type (land ↔ sea)**
  (Puede quitar área de regiones del tipo contrario (tierra ↔ mar)) so the sea keeps its area.
- Export: **File › GeoJSON** › **Export** (Exportar) › **Export .zip** (Exportar .zip: land and sea regions, borders,
  cities, units, minerals, nations).

### Background, borders and minimap
- **Background image** › **Export** the terrain (zone, detail, PNG/JPG, borders as a separate layer), edit it in an image
  program, then **Import image…** (Importar imagen…). Also **Import minimap…** (Importar minimapa…) and **Generate
  minimap** (Generar minimapa).
- **Redraw borders** repaints the border lines on the background from the region outlines, in the **MH1 borders** or
  **MH2 borders** style. **Restore background** brings back the original World terrain where no border is drawn.
- These write to the editor project; the game gets them with **Install**.

### Save, Install and Adapt
- **Save** (map editor) writes the editor project; it refuses a broken save and writes nothing in that case. If the save
  adds, deletes or merges regions, it also updates the scenarios of this regionpack (see
  [How saving works](#how-saving-works-read-this-first)).
- Saving to `World` asks first. Make your own copy before you edit instead: see
  [Your first map change](#your-first-map-change).
- **Install** copies the project into the game. The first time, **Where to save the map changes?** (¿Dónde guardar los
  cambios del mapa?): **In the current regionpack «X»** or **In a new regionpack (copy of the current one):** (En un
  regionpack nuevo (copia del actual):) with a name and the **Scenarios that will use the new regionpack:** (Escenarios
  que pasarán a usar el regionpack nuevo:). Then you choose which scenarios are updated. Don't install over `World` unless you
  want every World scenario changed.
- A scenario's regions must be exactly its regionpack's regions, or the game says *Error creating local game*. Next to
  **Scenario** the map editor shows **✓ matches the map** (✓ coincide con el mapa) or a red ⚠ warning, with **Adapt**
  (Adecuar). Adapt adds and removes regions using the regionpack changelog (owners, population, cities and units move with
  the land). Then **Save scenario**.

### Regionpacks
- **Create one from World or another pack**: copy it first, then edit the copy, exactly as in
  [Your first map change](#your-first-map-change): **File › Save as…**, tick your scenarios in **Scenarios that switch to
  the copy** (none ticked = the copy is only a backup), **Create copy**, choose the copy in **Regionpack**, edit, **Save**,
  **Install**. Tick **Also copy the editor project** only to carry over changes you saved but did not install.
- **Fictional world**: **+ New** next to **Regionpack** › **Create regionpack from scratch** (Crear regionpack desde cero):
  name, start full of sea, empty or full of land (or **Build it from a GeoJSON** (Construirlo a partir de un GeoJSON)),
  and a background (sea colour or an image). Build it with the usual tools; **Install** when it has at least one region.
- **Switch a scenario to another pack**: scenario editor › **regionpack** selector in the bar, or **Global Data** › the
  `Scenario` entry › **Regionpack (map)** (Regionpack (mapa)) › **Use this regionpack** (Usar este regionpack) / **Adapt according to the
  changelog** (Adecuar según el changelog), or **Map compatibility…** › choose the pack › **Apply**. Then **Save scenario**.
- **Port a pack between MH1 and Gold** (both games installed): map editor › **⇄ Convert to Gold** (or **⇄ Convert to MH1**)
  › tick **Regionpack «X»**, choose **Name in Gold** (Nombre en Gold) › **Convert and write to Gold** (Convertir y
  escribir en Gold). It converts what is installed (uninstalled project changes don't go) and never overwrites. Don't copy
  a pack folder between games by hand: the terrain textures differ.

### Convert a scenario between MH1 and Gold
1. Scenario editor, open the scenario › **Export to Gold…** (or **Export to MH1…**).
2. In **Convert scenario** (Convertir escenario): **Target game** (Destino), **New folder (in the target scenarios)**
   (Carpeta nueva (en scenarios del destino)), **What to merge** (Qué fusionar; all shared data and sprites is
   recommended), **Colors** (Colores; convert to the target palette, off by default), **Infrastructure
   (TransportationLevel)** (Infraestructura (TransportationLevel)), **New research** (Investigación nueva), **MH1 partisan
   event** (Evento de partisanos de MH1), **Images (ui/: flags, portraits…)** (Imágenes (ui/: banderas, retratos…)) and
   **Regionpack (map)** (by default it also converts the pack if the target lacks it or has other regions).
3. **Convert** (Convertir). The original is never touched. Then **Switch to Gold and open «…»** (Cambiar a Gold y abrir «…»).
- The map editor's **⇄ Convert to Gold** can convert the scenario and its regionpack together (tick both).

What to test after converting:
1. Read the whole summary, not only its last line. It has a **check: N of N passed** (comprobación: N de N bien) line,
   and after it any lines starting with **PROBLEM (the game may not load it)** (PROBLEMA (el juego puede no cargarlo)), then warnings and the report file. A good conversion has
   N of N and no PROBLEM line.
2. In the target game: **Validate** shows 0 errors, and the map editor shows **✓ matches the map**.
3. Custom flags and portraits: if you chose not to copy images, the ones the scenario's own `ui` tables point to are still
   copied, and the check warns about table entries whose image is missing.
4. Load it in the game with the [game log](#read-the-game-log) recording and play a few turns.

### Import from other games
Scenario editor › **⇪ Import from another game…**. It creates a **new MH1 scenario** (choose **MH1** in **Game** first)
on a special regionpack that must be installed in MH1; if only its editor project exists, the window offers to install it.
The other game's files are only read.

| Source | Regionpack | What comes over |
|---|---|---|
| **Making History II** (game and Workshop) | WorldMoreRegions or WorldMoreRegionsRivers | nations, owners, population, terrain, cultures, cities, resources, units, wars, alliances, needed research |
| **Making History: The Great War** / **The Second World War** | WorldTGW if installed, else WorldMoreRegions(+Rivers) | as MH2; old units become the closest MH1 type |
| **Hearts of Iron IV** (or a mod that keeps its map) | WorldHOI4 | 1936 or 1939: owners, population, cities, capitals, factories as IPUs, ports, resources, colours, governments, flags (no units, research or diplomacy) |
| **Pax Historia** preset | the base scenario's | the political map over an MH1 scenario you choose |

- Fill in the source, **Units, research and AI from** (Unidades, investigación e IA de: the MH1 template), **Name
  (folder)** and **Display name**, then
  **Convert** / **Import**.
- Pax Historia has no export: open the preset on paxhistoria.co, press «Play Now» until the map shows, open the browser
  console (F12), paste the code from **Copy the code** (Copiar el código) and press Enter; it downloads `pax_….json`.
  Choose that file and the **Base scenario** (Escenario base). Needs internet.
- **Europa Universalis IV** has no button: it is a command-line tool of the source version (`tools/eu4_import.py`, see the
  LLM guide) and needs the WorldEU4 regionpack.
- Workshop scenarios belong to their authors: converting for your own use is fine; publishing the result needs their permission.
- To play an import in Gold, convert it afterwards with **Export to Gold…**.

### 3D models
Open **Editors › 3D models** and pick the **Scenario**.
- **Look at a model**: click it in **Unit models** (**Only the scenario's own** (Solo los propios del escenario) filters).
  **Export**: **glTF (.glb)** (opens in Blender) or **OBJ (.zip)**.
- **Change a texture**: **Edit texture** (Editar textura) › pick the texture › **Export PNG** (Exportar PNG) or **Export
  TGA** (Exportar TGA), edit it at the same size › **Import texture (replaces the selected one)…** (Importar textura
  (reemplaza la elegida)…) › **Save to scenario and link** (Guardar en el
  escenario y vincular). Same proportions at another size are accepted; other proportions are refused. Don't replace the
  `*-Decal.tga` insignia: the game sets it per country.
- **Import a model**: the selected model is the template (its nodes, animations and the shapes in **Keep** (Conservar)
  stay).
  1. In **Import model (mesh and bones)** (Importar modelo (malla y huesos)), choose the file: `.glb`, `.gltf` + `.bin`, `.obj` + `.mtl`, `.fbx`, `.nif`, `.blend`
     (needs Blender installed), or a `.zip` with the model and its textures. With `.obj`, `.gltf`, `.fbx` or a `.nif` with
     external textures, select the model **and** its side files and images together (Ctrl+click), or it imports without
     textures; the editor lists the files the model names that you did not select.
  2. **.nif axes** (Ejes del .nif), **Keep**, **Same size as the template model** (Mismo tamaño que el modelo de la
     plantilla), **Default node** (Nodo por defecto) if needed.
  3. **Preview**, then **Save to scenario and link**.
- Saving writes `<scenario>\ui\art\3D\Custom\<name>.nif` and its textures next to it as `<name>_<n>.tga` (`.png` and
  `.jpg` are converted), and points the unit's sprite there. `<name>` is the Sprite's name in plain ASCII: accents dropped,
  punctuation turned into `_` (and spaces too in texture names), at most 64 characters, with `_2`, `_3`… if another unit's
  model already uses it. The sprite's file name in the SpriteLib shows the exact name. A scenario without its own sprite tables gets a copy of the
  current game's first. **Save SpriteLib** (Guardar SpriteLib) is only for other pending changes. While an import
  preview is not saved, texture editing is blocked.
- Official models keep their textures inside the `.nif`: a loose `.tga` next to them changes nothing. To retexture one,
  use **Edit texture** and save.
- Made the model in **NifSkope**? Keep the file at version 10.2.0.0 (10.1.0.0 also works), give textures a bare file name
  (`body.tga`, not `C:\...\body.tga`, or the unit shows pink) and put the image next to the `.nif`. Files from newer games
  (e.g. Civilization IV, 20.0.0.4) don't load in Making History: import them here instead, onto a game model.
- When you convert the scenario to Gold, the model files and textures go with it.
- Check it: reopen the model list, then look at the unit on the map and in combat in the game. A pink or plain-coloured
  unit means the game did not find its texture.

### Validate before playing
- **Scenario editor › Validate**: the **Validation** (Validación) window lists errors (the game will probably not load the scenario, or
  will lock) first, then warnings (aviso); the list at the top filters **All / Errors only / Events** (Todos / Solo errores /
  Eventos). Click an issue to open its object. Fix buttons work in memory; then **Save scenario**:
  - **Fix all** (Arreglar todo): every automatic fix at once (capitals, diplomacy, misspelt nation names, out-of-range values).
  - **Assign a capital to all** (Asignar capital a todas): surrendered nations without a capital to be freed with.
  - Diplomacy that differs between two countries: **Highest value** (Cifra más alta), lowest, average, or
    **Fill in the missing ones**.
  - **Set strPlayer on all actions**, region and nation name replacements, duplicate nations, landless alliance members.
  - Events that lock or repeat, among others: an event sent to other countries than the window it waits for (it fires
    every turn), a region handed back to the country that just signed peace (the choice fails), and region transfers
    without an owner check for that region (the message lists the regions).
- **Map editor › File › Validate**: everything that would block a save or give problems (broken outlines, empty regions,
  duplicate names, badly marked seas, scenarios that don't match). **Copy** (Copiar) puts the list on the clipboard.
- Aim for 0 errors in both before you play or share.

### Read the game log
The game explains load errors only in hidden debug messages. To read them:
1. Scenario editor › **🩺 Game log…**, or in the Validation window **🩺 The game does not load it…** (🩺 El juego no lo
   carga…).
2. **Start recording** (Empezar a registrar).
3. Start the game through Steam and load the scenario until it fails. Close the game.
4. Stop recording: either close the black window that opened (or press Ctrl+C in it), or press **Stop recording**
   (Terminar el registro), depending on how the editor recorded.
5. **Read the latest log** (Leer el último registro): the editor explains which step failed and how to fix it.
The logs stay in the data folder, `logs\juego_<date>.log`.

### Share your mod
- What to zip, from the game folder:
  - the scenario folder, `Modern Europe\system\scenarios\<scenario>\` (it includes your flags, images and 3D models);
  - if the scenario uses your own regionpack (not `World`), its folder `Modern Europe\system\DisplayLibraries\Maps\<regionpack>\`,
    installed (press **Install** before zipping).
- Players unzip both into the same places in their game.
- If you chose **Replace the defaults** when saving, your changes are in the game's shared ScenarioDefaults, outside the
  scenario folder: they don't travel with the zip, and they changed your other scenarios. For a mod, use
  **Save as a new scenario**, which keeps that data inside the scenario folder.
- Anthems added with **♪ Anthems…** are global game files, not part of the scenario folder. To ship them, add the
  files **Install** wrote: `Modern Europe\system\UI\sounds\anthem_<country>.wav` and `Modern Europe\system\UI\SoundPack.xml`.
  Your `SoundPack.xml` replaces the player's, including any anthems they added themselves. `<country>` is the country
  name in lower case with accents dropped and symbols other than spaces, `_` and `-` removed («España» → `espana`); the
  track in `SoundPack.xml` is `Anthem<name without spaces or symbols>`. A name with non-Latin or accented letters, or
  one whose file or track another country already uses (e.g. «Congo» and «CONGO»), gets an extra `_<6-character code>`
  (`anthem_espana_f13d24.wav`), so each country keeps its own file.
- MH1 and Gold need separate packages: [convert](#convert-a-scenario-between-mh1-and-gold) the scenario (and port the
  regionpack) for the other game, and test each one in its game.
- Run **Validate** in both editors first, and say in the description which game it is for.

### AI chat commands (talk with the CPU nations)
The AI chat is a separate program (the **CPU AI LLM chat mod**; from the source, `SP Chat.bat` and `AI Player.bat`
in the repository root, which run `tools\sp_chat.py` and `tools\ai_player.py`; before the first single-player use, run
`python tools\sp_chat_mod.py install` once to show the chat bar): an LLM
answers in the game's diplomatic chat as the leaders of the CPU nations. It uses the provider and key of the editors' AI
chat. Name a country in the general chat and its leader answers; `/chat @France @Italy` opens a chat with those nations
(several words: `United_Kingdom`). Lines that start with `/` are commands: they run on your computer, without the LLM.
- **/help** (or **/ayuda**) lists every command, over several chat lines.
- A command that fails answers «Error: …» and the other commands of the same message still run; a bare or incomplete
  command answers with its usage, «Uso: …».
- Main commands: `/order <country> <order>` (that country obeys), `/yesman on|off` (the CPU nations accept whatever you
  ask), `/relations improve|reset <country> <country>`, `/relations set <country> <country> <0-1000>`,
  `/advisor military|economy|diplomacy [question]`, `/summit @country @country ...`, `/editor <phrase>` (only with
  `/yesman on`), `/merge <country that joins> <country it joins>`, and the CPU nation's own moves (`/declare war`,
  `/peace`, `/alliance join|leave`, `/trade`, `/troops move`, `/proposals`, `/accept`, `/reject`...).
- Host tools (SP Chat only: in a single-player game, or for the host of a multiplayer game hosted with SP Chat):
  `/surrender <country> <victor> [region, ...]`, `/alliance force <country> <country>` and
  `/independence <country> <new nation of the scenario> [region, ...]`. `/independence` needs `/yesman on` and
  `event_actions: true` in `%USERPROFILE%\.mheditor\sp_chat.json`.

**Multiplayer.** Two ways:
- The host runs `SP Chat.bat` (SP Chat works when you host; it does not join other people's games): every player can
  talk and negotiate with the CPU nations, but `/order`, `/yesman`,
  `/relations`, `/ideology`, `/editor`, `/merge`, `/independence`, `/surrender` and `/alliance force` obey only the host,
  and the host's `/yesman` favours only the host.
- `AI Player.bat`: an LLM joins a hosted game as one nation (with a second license key of your own; settings in
  `%USERPROFILE%\.mheditor\ai_player.json`). Its commands are not tied to the host: they are gated by alliance. Only its
  allies can turn `/yesman` on. Until an ally does, `/parlanchin`, `/merge` of its nation and its other game-changing
  commands obey only its allies; with `/yesman` on, any player can give them. `/surrender`, `/independence` and
  `/alliance force` are refused (they move other nations, so they exist only in SP Chat). `/summit` needs two nations and opens a group chat
  with them.

---

## 4. Troubleshooting and FAQ

**The game doesn't list my scenario, or it says *Error creating game* / *Error creating local game*.**
- Check that the scenario is in the right game: **Game** in the editor and **📁 Scenario** show where it is. An MH1 scenario
  must be converted to run in Gold, and the reverse.
- Did you press **Save scenario**? Changes are in memory until then. Map shape changes also need **Install**.
- Two scenarios with the same internal name show as one. This happens when a scenario folder is copied by hand inside
  `scenarios\`. Move the hand-made copy out of `scenarios\` and make the copy with **＋ New scenario** › **Based on**
  «copy of X», which gives it its own name (the converter does this too).
- Regions don't match the regionpack: **Adapt**, then **Save scenario**. A red «⚠ the game will not load it» next to
  **Scenario** in the map editor means regions are saved but not installed: **Install**.
- Run **Validate** and read the [game log](#read-the-game-log). If the log shows *Error loading area map data*, the
  scenario's regionpack is not installed in this game: **Install** or port it, or switch the scenario to another pack.
- MH1 shows dates before 1601 garbled: start scenarios in 1601 or later.

**A turn never ends.**
- **Validate** › **Set strPlayer on all actions** › **Save scenario**.
- Other causes Validate also reports: a decision window with no choices, an event that renames a region or changes its
  culture, a peace without checking the war still exists, transferring regions before peace.
- If your country is in an alliance, a war vote may be waiting for your answer.

**Units or cities are not drawn in Gold** (or the map has no political colours).
The scenario was copied into Gold by hand. Convert it with **Export to Gold…** instead: it merges the sprite tables,
copies the missing ones and fixes the map views. For your own models, saving them in the 3D model editor adds any missing sprite.

**Textures are missing.**
- An imported 3D model is white or plain: select the `.mtl` / `.bin` and texture files together with the model, or use a
  `.zip`, then save again.
- A nation shows no flag: **Import flag…** in its sheet, or **Fill in the missing ones**.
- Wrong colours or seams on a map in the other game: the regionpack folder was copied between MH1 and Gold. Port it with
  **⇄ Convert to Gold / MH1** instead.
- The model editor's info panel and **Validate** warn about missing unit model entries.

**The map or the 3D viewer is blank.** They load their drawing libraries from the internet: connect and press
**Editors › Reload**.

**The game says *Invalid License Key*.**
That is a Windows registry problem of the game, not of your scenario. The editor no longer fixes it (since 4.0). Follow the
[Steam guide 645617172](https://steamcommunity.com/sharedfiles/filedetails/?id=645617172). If you run the editor from
source: `python tools/licencia_juego.py fix`.

**The editor did not find my game.** Use **MH1 folder…** / **Gold folder…** in **Game**.

**The page looks old after updating.** **Editors › Reload**, or Ctrl+F5 in the browser.

**Running from source, the console says «Ya hay un editor abierto en http://localhost:8765…»** (an editor is already
open). Another editor already uses that port and this one reuses it; close the other one first if you want a fresh start.

**Reporting a bug.** Open an issue at
[github.com/avlopezparra/making-history-1-and-gold-editor/issues](https://github.com/avlopezparra/making-history-1-and-gold-editor/issues)
(or ask on [Discord](https://discord.com/invite/gFJyCjWEnr)). Say what you clicked and what you expected, and attach:
the diagnostic log (**Credits / contact** › **Open log** or **Copy log** (Copiar log)), the **Validate** list, and the
game log if the game was involved.

---

## 5. More help
- **For AI assistants**: the release zip contains `MHEditor\LLM_GUIDE\`. Point your assistant to `LLM_GUIDE\SKILL.md` first
  (in the source repository: [skill/making-history-modding/SKILL.md](skill/making-history-modding/SKILL.md)). It covers the
  same tasks with command-line tools and the editor's HTTP API.
- Feature history: `CHANGELOG_*.md` in the repository.
- Community, news and regionpacks: [Discord](https://discord.com/invite/gFJyCjWEnr) and the
  [GameBanana hub](https://gamebanana.com/games/6530) (**GameBanana Hub** button).

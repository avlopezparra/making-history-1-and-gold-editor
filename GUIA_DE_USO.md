# Guía de uso de MHEditor (Making History 1 & Gold Editor 4.4)

Cómo usar el editor para crear y cambiar escenarios, mapas (regionpacks), imágenes y modelos 3D de unidades de
**Making History: The Calm and The Storm (MH1)** y **Making History Gold**. Pensada para jugadores y modders.

- Versión en inglés: [USER_GUIDE.md](USER_GUIDE.md).
- Los nombres de los botones son los que muestra el editor en español. Si usas la interfaz en inglés, la guía inglesa
  los da en inglés con el nombre español entre paréntesis.
- Si trabajas con un asistente de IA (Claude Code, Codex, ChatGPT…), dale la guía para LLM: mira la [sección 5](#5-más-ayuda).

## Contenido
1. [Instalar y arrancar](#1-instalar-y-arrancar)
2. [Recorrido por los editores](#2-recorrido-por-los-editores)
3. [Tareas habituales](#3-tareas-habituales)
4. [Problemas frecuentes](#4-problemas-frecuentes)
5. [Más ayuda](#5-más-ayuda)

---

## 1. Instalar y arrancar

### Qué necesitas
- Windows 10 u 11 de 64 bits. La ventana del editor usa Microsoft WebView2, que Windows 11 ya trae.
- MH1 y/o Gold instalados (Steam o el instalador de Muzzy Lane). El editor no incluye archivos del juego.
- Internet:
  - El mapa (editor de mapa y pestaña **Mapa** del editor de escenarios) y el visor de modelos 3D cargan sus bibliotecas
    de dibujo desde internet (unpkg.com). Sin conexión se quedan en blanco.
  - También para: buscar actualizaciones, contornos de OpenStreetMap, banderas desde una URL o Wikidata y el
    importador de Pax Historia.

### Descarga y primer arranque
1. Abre la [página de Releases](https://github.com/avlopezparra/making-history-1-and-gold-editor/releases/) y descarga
   **MHEditor.&lt;versión&gt;.zip** (por ejemplo `MHEditor.4.4.zip`).
2. Descomprímelo en una carpeta normal (no dentro de la carpeta del juego).
3. Abre `MHEditor\MHEditor.exe`. Cargar el mapa tarda unos segundos; luego aparece el editor **Mapa (regiones)**.

### Encontrar el juego
El editor busca MH1 y Gold solo: en todas las bibliotecas de Steam, en las entradas del juego en el registro, en las
carpetas del instalador de Muzzy Lane y en las carpetas habituales de cada disco. Una carpeta vale solo si contiene
`Modern Europe\system\scenarios`.

Si no encuentra un juego, su entrada en el selector **Juego** dice «(no instalado)». Elige **Carpeta de MH1…** o
**Carpeta de Gold…** en ese mismo selector y escribe la carpeta que contiene `Modern Europe`. El editor la recuerda.

### Elegir el juego y el idioma
- Selector **Juego** (grupo Ver del editor de mapa; arriba a la izquierda en el de escenarios): MH1 o Gold. Cada juego
  tiene sus propios proyectos de mapa y escenarios. Si el editor de escenarios tiene cambios sin guardar, te pide
  guardarlos o **Descartar y cambiar** antes.
- Selector de idioma: Español / English / Русский. En el editor de mapa está en el grupo **Ver**; en las demás páginas,
  al final de la barra, a la derecha. La página se recarga en ese idioma. El menú de la ventana cambia de idioma la
  próxima vez que abras MHEditor.
- El botón junto al selector de idioma cambia entre tema claro y oscuro.

### Palabras que usa esta guía
- **Regionpack**: un mapa. Las formas de las regiones, el fondo de terreno y el minimapa que comparten uno o varios
  escenarios. Está en `DisplayLibraries\Maps\<nombre>\` del juego; el escenario solo dice qué regionpack usa.
- **World**: el regionpack original del juego. Lo usan todos los escenarios oficiales.
- **Proyecto del editor**: la copia de trabajo de un regionpack que usa el editor (carpetas `editor_proyecto…` en la
  carpeta de datos). Los cambios de forma van ahí primero; **Instalar** los copia al juego.
- **Propietario / Controlador**: de quién es una región / quién la tiene ahora. Son distintos cuando está ocupada en una guerra.
- **Países históricos**: las naciones que consideran suya una región y pueden querer recuperarla.
- **ScenarioDefaults**: los archivos de datos compartidos del juego (plantillas de unidad, investigación, fábricas,
  eventos…) que leen muchos escenarios en vez de tener su propia copia.
- **strPlayer**: el campo de una acción de evento que dice qué país la hace (declarar la guerra, un embargo…).
- **Sprite**: la entrada del juego que une una unidad con su modelo 3D (un archivo `.nif`). Las listas de sprites son las
  *tablas de sprites* o *SpriteLib*.
- **IPUs**: unidades de producción industrial, la capacidad de las fábricas de una ciudad.
- **Nodos**: los puntos del contorno de una región.
- **Nombre interno**: el nombre del escenario dentro de su `scenario.xml`. El editor le pone el nombre de la carpeta cuando
  crea o copia un escenario.

### Dónde van los archivos
| Qué | Dónde |
|---|---|
| Escenarios | `<juego>\Modern Europe\system\scenarios\<escenario>\` |
| Regionpacks (mapas) | `<juego>\Modern Europe\system\DisplayLibraries\Maps\<regionpack>\` |
| Banderas y escarapelas que importas | `<escenario>\ui\art\2D\countries\<nación>\` |
| Modelos 3D que guardas | `<escenario>\ui\art\3D\Custom\` |
| Datos del editor: proyectos de mapa (`editor_proyecto…`), informes de conversión (`backup\conversiones\`), registros del juego (`logs\`), `MHEditor.log` (un servidor de prueba arrancado con `--escenarios` lo escribe en esa carpeta) | la carpeta de datos del editor: junto a `MHEditor.exe` si esas carpetas ya están ahí; si no, `Documentos\MHEditor`. El menú **Ayuda › Carpeta de datos** la abre |

### Cómo se guarda (léelo primero)
| Cambiaste | Pulsa | Qué se escribe |
|---|---|---|
| Datos del escenario: naciones, dueños, ciudades, unidades, eventos… (en cualquiera de los dos editores) | **Guardar escenario** | los archivos del escenario en la carpeta del juego |
| Formas de las regiones, fondo, fronteras (editor de mapa) | **Guardar** y luego **Instalar** | **Guardar** solo escribe el proyecto del editor. El juego no ve nada hasta **Instalar** |

Si cambias la forma de una región, pulsas **Guardar** y abres el juego, verás el mapa de antes: falta **Instalar**.

Algunas acciones escriben en la carpeta del juego en el momento:
- Un **Guardar** del mapa que añade o elimina regiones, y unificar regiones (que se guarda solo, sin **Guardar**),
  también escriben esas regiones en todos los escenarios que usan el regionpack (opción **Registrar regiones nuevas en
  los escenarios del regionpack** de **Opciones**). Hasta que pulses **Instalar**, el juego no carga esos escenarios. El
  editor pregunta **Instalar ahora** o **Más tarde** y, junto a **Escenario**, muestra en rojo «⚠ el juego no lo
  cargará: N región(es) aún sin instalar» con un botón **Instalar**.
- **Guardar como…**, **+ Nuevo** escenario, convertir, importar y escribir imágenes o modelos 3D.
- Los himnos van aparte: en **♪ Himnos…**, **Importar audio** solo deja el himno preparado; llega al juego cuando pulsas
  **Instalar** en esa misma ventana.

### Copias de seguridad y trabajar sobre copias
Por defecto el editor no guarda copias extra de tus archivos. La única excepción son los himnos: su **Instalar** copia
antes los archivos de sonido que cambia en `backup\himnos\` (`backup\gold\himnos\` en Gold) de la carpeta de datos.
Lo que te protege:
- Editor de mapa, grupo **Historial**: **Deshacer** / **Rehacer** (Ctrl+Z / Ctrl+Y) deshacen lo que editaste desde el
  último **Guardar**.
- Editor de mapa, grupo **Archivo**: **Volver** regresa al estado anterior al último **Guardar**, y el **Rehacer** de al
  lado vuelve a aplicar un guardado del que volviste. Necesitan la casilla **Historial** de ese mismo grupo marcada (lo
  está por defecto). Este historial se borra cada vez que arranca el editor: después de reiniciarlo no puedes volver a
  guardados anteriores.
- Cada regionpack guarda un changelog con todos sus cambios.
- Editor de escenarios: **Revertir** descarta todos los cambios sin guardar.
- Las conversiones y los traslados nunca sobrescriben: rechazan un nombre que ya existe.

Consejos:
- Para hacer una variante de un escenario, no copies su carpeta a mano dentro de `scenarios\` (dos escenarios con el
  mismo nombre interno salen como uno solo en el menú del juego). Usa **＋ Nuevo escenario** › **Basado en** «copia de X»
  (mira [Abrir o crear un escenario](#abrir-o-crear-un-escenario)): le pone a la copia su propio nombre.
- Antes de cambios grandes, también puedes copiar la carpeta del escenario (o del regionpack) a un sitio **fuera** de la
  carpeta del juego.
- Para probar cambios de mapa sin tocar el regionpack original (sobre todo `World`), haz una copia del regionpack
  **antes** de editar, como en [Tu primer cambio de mapa](#tu-primer-cambio-de-mapa). **Archivo › Guardar como…** copia
  el regionpack **tal como está instalado** en la carpeta `Maps` del juego (nombre por defecto
  `<regionpack>_respaldo_<fecha>`). Los cambios guardados que no instalaste solo van si marcas **Copiar también el
  proyecto del editor (para seguir editando la copia)**. Lo que no has guardado nunca va, y el editor sigue en el
  original: al elegir la copia en **Regionpack** se descarta.
- Para que el editor guarde también los archivos originales antes de sobrescribirlos: abre una consola en la carpeta
  `MHEditor` y ejecuta `set MH_RESPALDOS=1` y luego `MHEditor.exe`. Las copias van a `backup\` (`backup\gold\` en Gold)
  de la carpeta de datos.

### Abrir el juego
Arranca el juego desde Steam (la biblioteca de Steam, o `steam://rungameid/6250` para MH1 y `steam://rungameid/371190`
para Gold). Abierto directamente, `makehist.exe` falla si Steam no está abierto y con la sesión iniciada.

### Actualizar el editor
El editor busca una versión nueva una vez al día (y el botón **Buscar actualización**, en todas las páginas, lo comprueba
en el momento). Para actualizar:
1. Mira antes **Ayuda › Carpeta de datos**. Ahí están tus proyectos de mapa, los informes de conversión y los registros;
   los escenarios y regionpacks están en la carpeta del juego y no se ven afectados.
2. Descarga el nuevo **MHEditor.&lt;versión&gt;.zip** de Releases y descomprímelo.
   - Si la carpeta de datos es `Documentos\MHEditor`: puedes borrar la carpeta `MHEditor` antigua y usar la nueva.
   - Si la carpeta de datos está dentro de la carpeta `MHEditor` antigua (carpetas como `editor_proyecto…` y `backup`
     junto a `MHEditor.exe`): descomprime la versión nueva encima de la antigua, o mueve esas carpetas junto al nuevo
     `MHEditor.exe`. Si no, la versión nueva arranca sin tus proyectos de mapa.

### Usarlo desde el código (opcional)
Con Python 3.12+: `pip install -r requirements.txt` y luego doble clic en `Region Editor.bat` o `Scenario Editor.bat`
(navegador) o `Editor (window).bat` (ventana propia), o `python tools/mheditor_app.py`. Más detalles en el README del repositorio.

---

## 2. Recorrido por los editores

### Pasar de un editor a otro
- Menú **Editores**: **Mapa (regiones)**, **Escenarios**, **Imágenes**, **Modelos 3D** y **Recargar**. Si hay cambios sin
  guardar, pregunta antes de salir de la página.
- Enlaces dentro de las páginas: **Escenarios** y **Modelos 3D** en el grupo Archivo del editor de mapa;
  **Editor de mapa ↗**, **Modelos 3D ↗** y **Comparar / partidas ↗** en el de escenarios. Se abren en otra ventana.
- Todos los editores trabajan sobre el juego elegido en **Juego**.
- En el editor de mapa, «Ver» son dos cosas: el botón **Ver** del grupo **Modo** y el grupo **Ver** de la barra (Juego,
  Regionpack, Escenario…). Esta guía escribe **modo Ver** para lo primero y **grupo Ver** para lo segundo.

### Editor de mapa (regiones)
El mapa del mundo de un regionpack, con los dueños de un escenario. Elige los dos en el **grupo Ver**: **Regionpack** y
**Escenario**. Recuerda: **Guardar escenario** para los dueños, **Guardar** + **Instalar** para las formas
([Cómo se guarda](#cómo-se-guarda-léelo-primero)).

La barra tiene estos grupos:
- **Modo**: **Ver** para mirar el mapa y cambiar de quién son las regiones; **Editar forma** para cambiar sus contornos.
- **Propiedad**, en modo Ver: **Seleccionar** una región, **Múltiple** para elegir varias, **Pintar propiedad** con su
  lista **País** y la casilla **Controlador**, el resaltado **Regiones nuevas** y **Guardar escenario**.
- **Edición** y **Área**, en modo Editar forma: **Seleccionar**, **Modificar** (arrastrar nodos), **Insertar** (añadir un
  nodo junto a un lado de la región seleccionada), **Borrar** (un nodo), **Centro** (arrastrar el centro de la región, el
  punto amarillo), **Recortar**, **Crear región**, **Importar GeoJSON** y **Ajuste** (cuánto se pegan los clics a los nodos).
- **Historial**: **Deshacer**, **Rehacer**, **Topología** (un nodo compartido se mueve en todas las regiones que lo usan,
  sin huecos ni solapes).
- **Fondo**: **Imagen de fondo**. **Cerrar huecos** rellena rendijas pequeñas entre regiones.
- **Ver**: **Juego**, **Regionpack** (📁 abre su carpeta) y **+ Nuevo** (un regionpack nuevo vacío), **Escenario** (📁, y
  **+ Nuevo** para un escenario vacío sobre este regionpack), el indicador de compatibilidad (mira
  [Adecuar](#guardar-instalar-y-adecuar)), **⟳ Refrescar** (volver a leer del disco), **⇄ Convertir a Gold / MH1**,
  **Colorear** **por región** / **por país** y el selector de idioma.
- **Archivo**: **GeoJSON**, **Guardar**, **Descartar** (tirar lo no guardado), **Volver**, casilla **Historial**,
  **Rehacer**, **Validar**, **Restaurar fondo**, **Redibujar fronteras** con **Fronteras MH1** / **Fronteras MH2**
  (finas, como en Making History II), **Guardar como…** e **Instalar**.

Bajo el mapa, **Capas** muestra las **Ciudades**, **Minerales** y **Unidades militares** del escenario elegido. El panel
derecho muestra la región en la que haces clic, **Opciones**, **Cambios sin guardar**, **Informe** y el **Changelog del
regionpack**. Busca una región por su nombre en **Buscar región…**.

### Editor de escenarios
Hace lo mismo que el editor de escenarios del propio juego (`ed.exe`, en la carpeta del juego), con más herramientas.
La barra:
- Archivos: **Juego**, **Abrir escenario…**, **＋ Nuevo escenario**, **⇪ Importar desde otro juego…**, el selector
  **regionpack**, **📁 Escenario**, **📁 Regionpack**, **Guardar escenario**, **Revertir**, **Refrescar**, **Validar**.
- Herramientas: **⚔ Unidades en masa…**, **⇄ Regiones entre escenarios…** (copiar regiones con sus ciudades, recursos y
  unidades desde otro escenario, o exportarlas a un archivo), **🩺 Registro del juego…**, **Compatibilidad con el mapa…**,
  **Exportar GeoJSON**, **Importar GeoJSON…**, **Exportar a Gold… / Exportar a MH1…**.
- Casillas: **Partisans** (levantamientos en regiones ocupadas) e **Inclinar mapa 3D** (inclinación de la cámara al
  acercarse en el juego; desmarcada = siempre vista desde arriba).
- **♪ Himnos…**: añade himnos nacionales al juego. Escribe el **País** (su nombre exacto), elige un archivo de audio,
  **Importar audio** y luego **Instalar** en la misma ventana: solo **Instalar** los escribe en el juego. Son globales:
  cada uno suena con el país de ese nombre en todos los escenarios.

Debajo están las pestañas, más o menos así:
- Mundo y países: **Datos generales**, **Naciones**, **Rendidas** (naciones que empiezan la partida rendidas, sin
  tierra; un evento puede liberarlas después), **Jugador / IA**, **Colores**, **Ideologías**, **Culturas (etnias)**,
  **Países históricos**.
- Mapa: **Regiones de tierra**, **Regiones de mar**, **Ciudades**, **Recursos**, **Tipos de terreno**, **Infraestructura**.
- Fuerzas: **Ejércitos**, **Fuerzas aéreas**, **Flotas**, **Unidades al empezar**, **Aspecto 3D de unidades por país (tierra)** /
  **(aire)** y **Escala 3D (ciudades y unidades)**.
- Relaciones: **Alianzas**, **Guerras**, **Comercio**, **Ayudas** (ayuda enviada entre países), **Acceso militar** (quién
  puede mover tropas por el territorio de quién), **Diplomacia**, **Reacciones (guerra / embargo)**, **Eventos**.
- Reglas: **Plantillas de unidad**, **Producción de fábricas**, **Investigación**.

Cómo funciona:
- La lista de la izquierda muestra los objetos de la pestaña (**Filtrar…** para buscar). El botón **＋ Nuevo…** de la
  barra crea uno y dice qué crea: **＋ Nueva nación**, **＋ Nueva ciudad**, **＋ Nueva guerra**… Esta guía lo escribe
  **＋ Nuevo**.
- A la derecha, **Editar objeto** muestra la ficha del objeto; **Mapa** muestra el mapa con **Capa** (propiedad, regiones
  históricas, cultura, terreno, ideología, alianzas, guerras), **Selección múltiple** y **Mover y rotar elementos**.
- **Aplicar** deja los cambios de una ficha en memoria; **Revertir objeto** los descarta; **Validar ficha** comprueba solo
  ese objeto.
- Nada llega al juego hasta **Guardar escenario**. Si cambiaste datos que vienen de los ScenarioDefaults compartidos del
  juego, al guardar pregunta: **Sustituir los defaults** (cambia los archivos compartidos, así que cambian también todos
  los escenarios de la lista) o **Guardar como escenario nuevo** (una copia tipo mod con su propia copia de esos datos;
  el original no se toca).
- Los cambios que el editor hace por su cuenta nunca escriben en los ScenarioDefaults compartidos: dividir, añadir, quitar
  o renombrar una región, renombrar un país y adecuar a un regionpack (**Adecuar**) dejan como están las listas y
  referencias de esos archivos, y el informe muestra «AVISO: … archivos compartidos de ScenarioDefaults …». Para cambiarlas
  también, usa **Guardar como escenario nuevo** y repite el cambio en la copia.

### Imágenes
Menú **Editores › Imágenes**. Elige el **Escenario** y una pestaña: **Título y botones** (capas de imágenes, texto y
rellenos, **Escribir en el escenario…**), **Banderas y escarapelas** (bandera, escarapela, foto del líder,
**Vista previa** y luego **Escribir archivos…**) e **Iconos de unidades y productos**.

### Modelos 3D
Menú **Editores › Modelos 3D**. Elige el **Escenario**; a la izquierda la lista **Modelos de unidades**, en el centro el
visor (**Malla**, **Huesos**, **Centrar**) y a la derecha las herramientas de exportar, texturas e importar. Mira
[Modelos 3D](#modelos-3d-1).

### Comparar / partidas
Desde el editor de escenarios, **Comparar / partidas ↗**: **Comparar y traspasar** datos entre dos escenarios, o convertir
una **Partida guardada → escenario**.

### En todas las páginas
**Créditos / contacto** (versión, registro de diagnóstico con **Abrir log**, enlaces), **Únete al Discord**,
**GameBanana Hub** y **Buscar actualización** (el editor también lo comprueba una vez al día).

---

## 3. Tareas habituales

### Tu primer cambio, de principio a fin
1. Abre MHEditor y comprueba que **Juego** muestra el juego al que vas a jugar.
2. El menú **Editores › Escenarios** abre el editor de escenarios. Ahí, **＋ Nuevo escenario** › **Basado en**: «copia de»
   un escenario oficial › **Nombre (carpeta)** y **Nombre visible** › **Crear**. Ahora editas una copia; el original no
   se toca. La copia usa el mismo regionpack que el original (`World` en los escenarios oficiales), así que antes de
   cambiar la forma de las regiones lee [Tu primer cambio de mapa](#tu-primer-cambio-de-mapa).
3. Menú **Editores › Mapa (regiones)**, **grupo Ver** › **Escenario**: elige tu escenario nuevo. En **modo Ver**,
   **Seleccionar**, clic en una región, cambia su **Propietario** y pulsa **Aplicar**.
4. **Guardar escenario**.
5. Abre el juego desde Steam (mira [Abrir el juego](#abrir-el-juego)). Tu escenario está en la lista de escenarios del
   juego con su **Nombre visible**. Cárgalo y mira la región.
6. ¿No carga? Mira [Problemas frecuentes](#4-problemas-frecuentes).

### Abrir o crear un escenario
- Abrir: editor de escenarios › lista **Abrir escenario…**. El icono de MH1 o Gold que aparece al lado dice para qué juego
  está hecho el contenido del escenario; un escenario de MH1 en la carpeta de Gold (o al revés) hay que
  [convertirlo](#convertir-un-escenario-entre-mh1-y-gold).
- Nuevo: **＋ Nuevo escenario** › **Nombre (carpeta)**, **Nombre visible**, **Basado en** › **Crear**. **Basado en** ofrece:
  - «Scenario Template (plantilla)» (elegido por defecto si el juego lo tiene): el mapa entero de un país, listo para repartir.
  - «copia de X», para cada escenario: una copia entera de X (archivos, naciones, regiones) sobre el mismo regionpack, con
    el nombre nuevo. X no se toca. Si X tiene cambios sin guardar, el editor te pide guardarlos o descartarlos antes. Es
    la forma de hacer una variante de un escenario.
  - «vacío (sin naciones)»: entonces elige también su **Regionpack**. Después añades naciones y les das regiones. La
    lista incluye también los regionpacks que de momento solo existen en el proyecto del editor de mapa, marcados
    «(sin instalar en el juego)»: puedes crear el escenario sobre uno de ellos, pero el juego no lo carga hasta que pulses
    **Instalar** en el editor de mapa; el editor te lo avisa al crearlo.
- En el editor de mapa, **+ Nuevo** junto a **Escenario** crea un escenario vacío sobre el regionpack actual (con el mismo
  aviso si ese regionpack aún no está instalado).
- El nombre visible, las fechas y la descripción se cambian en **Datos generales**.

### Naciones, dueños, ciudades y recursos
1. Pestaña **Naciones** › **＋ Nuevo** para crear una nación. Su ficha tiene nombre, ideología, color, culturas, reservas
   iniciales, bandera y personalidad de la IA.
2. Dueños de las regiones, de tres maneras:
   - Editor de mapa: primero elige el escenario en **grupo Ver** › **Escenario**. Luego, en **modo Ver**,
     **Seleccionar**, clic en una región: **Propietario** y **Controlador**, **Aplicar** y luego **Guardar escenario**.
   - Editor de mapa, **Pintar propiedad**: elige el **País** y haz clic en las regiones. La casilla **Controlador** viene
     marcada, así que también cambia el controlador; desmárcala para cambiar solo el propietario.
   - Editor de escenarios, **Mapa** › **Capa** = **Propiedad (nación)**, elige la nación, con **clic modifica** marcado,
     y haz clic en las regiones.
   Una región conserva sus ciudades y recursos al cambiar de dueño.
3. Pestañas **Ciudades** / **Recursos** › **＋ Nuevo**. Muévelas en el mapa con **Mover y rotar elementos** (clic en una
   ciudad o unidad y luego clic derecho en el mapa para que mire hacia ese punto).
4. **Guardar escenario**.

### Población, terreno e infraestructura de una región
- Pestaña **Regiones de tierra** › clic en la región (o **Filtrar…** por su nombre). Su ficha tiene **Propietario**,
  **Controlador**, **Terreno**, **Población**, **Infraestructura (transporte)**, **Cultura** y **Agricultura**.
  Cámbialos, **Aplicar** y luego **Guardar escenario**.
- Para muchas regiones: **Mapa** › **Capa** = **Tipo de región (terreno)** o **Etnia (cultura)**, elige el valor, marca
  **clic modifica** y haz clic en las regiones.
- La pestaña **Infraestructura** no es por región: tiene los niveles de transporte, fortificación y agricultura del
  juego. **Niveles…** los añade, quita y edita (numerados desde 0), y **Copiar de…** trae los de otro escenario (por
  ejemplo los 11 de The Modern World Reloaded). Si los niveles vienen del archivo compartido de ScenarioDefaults, al
  guardar la primera vez se copia ese archivo al escenario; el original no se toca. Una región con un nivel que no existe
  impide cargar la partida: **Validar** lo avisa.
- **Duración del turno (semanas)** en la ficha del escenario: 1 es el juego original (7 días por turno); 2 está probado.
  Los eventos al azar siguen tirando una vez por turno y los eventos «en el turno N» caen más tarde en el calendario.

### Guerras y alianzas al empezar
- Pestaña **Guerras** › **＋ Nueva guerra**: una guerra por cada pareja **Atacante** / **Defensor**. Si alguno de los dos
  está en una alianza, pon también su **Alianza atacante** o **Alianza defensora**: si no, el juego borra la guerra al
  cargar (**Validar** avisa). **Aplicar** y luego **Guardar escenario**.
- Pestaña **Alianzas** › **＋ Nueva alianza**: su **Nombre** y sus **Miembros**. **Aplicar** y **Guardar escenario**.
- **Mapa** › **Capa** = **Alianzas** o **Guerras** las muestra en el mapa. Una guerra que debe empezar más tarde es un
  evento: mira [Eventos](#eventos).
- Pasa **Validar**: un miembro de una alianza sin tierra hace fracasar todas las guerras de esa alianza.
- Quitar muchas filas: en **Guerras**, **Comercio**, **Ayudas**, **Acceso militar**, **Alianzas** y **Diplomacia**, marca
  las filas (o **Seleccionar filtrado**, o **de/hacia país…** para todas las de un país) y pulsa **Borrar N**. Hasta
  **Guardar escenario**, **Revertir** lo deshace. Al quitar una alianza, sus guerras siguen entre los dos países.

### Unidades e investigación
- Pestañas **Ejércitos**, **Fuerzas aéreas**, **Flotas** › **＋ Nuevo**. Para muchos países a la vez: **⚔ Unidades en
  masa…** › elige los países y qué crear › **Vista previa** › **Crear**. La misma ventana puede añadir la investigación
  que esas unidades necesitan.
- Pestaña **Unidades al empezar**: marca los proyectos de investigación completados al empezar, **Aplicar a**
  **todos los países** o a uno, y **Aplicar**. **Marcar las que desbloquean unidades** es un buen punto de partida.
- El árbol de investigación (costes, requisitos, qué desbloquea cada proyecto) está en **Investigación**; los datos de
  las unidades en **Plantillas de unidad**; lo que fabrican las fábricas en **Producción de fábricas**.

### Colores, banderas e imágenes
- Pestaña **Colores**: el color de cada nación. **Paleta de Gold** / **Paleta de MH1** cambia el color de todas las
  naciones al de los escenarios oficiales de ese juego.
- Bandera: pestaña **Naciones** › la nación › recuadro **Bandera y escarapela** › **Importar bandera…** o
  **Importar escarapela…**. Al confirmar, los archivos se escriben en `ui\art\2D\countries\<nación>\` del escenario.
  **Completar las que faltan** genera los tamaños de bandera que faltan a partir de los que ya tiene.
- Más opciones (proporción, recorte, foto del líder, comparar con otro país): editor **Imágenes** › **Banderas y escarapelas**.
- Título y botones del menú del escenario: editor **Imágenes** › **Título y botones**.

### Naciones jugables y reacciones de la IA
- Naciones jugables: pestaña **Datos generales** › abre la entrada `ScenarioInfo` › **Países jugables (menú de inicio)** ›
  márcalos › **Aplicar países jugables** › **Guardar escenario**.
- Reacciones de guerra y embargo: pestaña **Reacciones (guerra / embargo)**. Cada fila se lee «si atacan a B, A reacciona
  contra el agresor». Elige **Reacciona** y **Si**, ajusta **Guerra contra el agresor** y **Embargo al agresor**
  (0 = nunca, 100 = casi seguro), y pulsa **Añadir** o **Guardar cambio**. **también al revés** añade la regla inversa.
  Muchos valores altos encadenan guerras pequeñas hasta una guerra mundial.
- Personalidad de la IA (agresividad, postura): la ficha de la nación y la pestaña **Jugador / IA**.
- Pestaña **Jugador / IA** › **IA global…**: reglas para todas las naciones del escenario (puntos para aceptar la paz,
  cambio de relación al firmar la paz según la postura, puntuación mínima para proponer una alianza), cada una con su
  botón para volver al valor del juego, y las listas de la IA por postura (solo lectura). Cambia poco y prueba: números
  mal elegidos pueden hacer que la IA no acepte nunca la paz. **Validar** avisa si las listas iniciales de una nación no
  corresponden a su postura.
- **Bloque ideológico…**: metas de la IA para un grupo de países. Cada miembro recibe la meta «formar alianza» con los
  demás (la misma que usan los escenarios del juego), así que su IA les propone pactos de defensa. Que los demás acepten
  depende de su IA: en las pruebas (The Politics of Appeasement, bloque Yugoslavia, Rumanía y Bulgaria, MH1 y Gold), a
  veces dos miembros se aliaron y a veces ninguno en pocos turnos. Si lo vuelves a crear con más miembros, se añaden a la
  meta que ya tenía cada uno (no se duplica). Si eliges rivales, se añade además «ayudar en una guerra» a los otros miembros contra ellos, pero
  en las pruebas (Hungría atacando a Rumanía, 22 turnos) ningún miembro le declaró la guerra. Para un resultado seguro
  crea la alianza en la pestaña «Alianzas» o usa eventos: «Declarar la guerra» con la condición «Un país está en guerra
  con la alianza de otro», o la alianza forzada.

### Eventos
1. Pestaña **Eventos**: cada evento en palabras sencillas; haz clic en uno para ver sus condiciones, efectos y elecciones.
2. **＋ Nuevo** › **Plantilla**: **Decisión con elecciones (ventana con botones)**, cambiar la ideología, ayuda de
   recursos, **Embargo comercial**, **Guerra programada (una vez; el jugador elige en una ventana)**, crear o liberar un
   país, crear unidades, estado aliado de la misma ideología, **Guerra por fecha (se repite hasta que haya guerra)** o
   **Protección de un aliado (si lo atacan, guerra o embargo)**.
3. En una decisión: **País del evento**, **Título de la ventana**, el texto y, en cada elección, **Botón**,
   **Explicación** y **Efecto**; **＋ Añadir elección** y **La IA elige** qué elección y con qué frecuencia (usa 100 %).
   Las elecciones extra empiezan con el efecto **Nada**. Si un jugador humano no responde, recibe la elección que no hace
   nada, como en los escenarios oficiales.
4. Los efectos de guerra, embargo y levantar un embargo tienen un campo **Quién**: el país que actúa (se guarda como el
   `strPlayer` de la acción). Déjalo en el país del evento o elige otro.
   Las listas de países empiezan en **(elige)**: escoge uno. El editor rechaza un efecto que bloquearía el turno y explica
   el motivo bajo **Añadir**: un país que actúa contra sí mismo, unidades en una región que no existe (las flotas pueden
   ir a una región de mar), una región que cambia de manos dos veces en la misma elección o un campo que no es un número.
5. **Crear** y luego **Guardar escenario**.
6. Pulsa **Validar**. Si aparecen acciones sin `strPlayer`, pulsa **Poner strPlayer en todas las acciones**: sin él el
   juego no sabe quién actúa y **el turno se queda bloqueado**. Los escenarios antiguos suelen necesitarlo una vez. Los
   eventos enviados a varios países sin un actor claro siguen marcados: pon **Quién** a mano.

Más opciones de los eventos:
- **Elecciones.** En el creador, **Quitar** borra una elección (siempre queda una) y **＋ Otro efecto** da varios efectos
  a la misma elección. En la ficha de un evento que ya existe, **Quitar elección** y **＋ Elección** hacen lo mismo. La
  elección por defecto de la IA pasa a otra que quede, y el editor avisa de los eventos que todavía nombran la elección
  quitada.
- **Repetir**: **Una vez** (hasta que se responda), **Cada turno** (una ventana cada turno), **Cada N turnos** o
  **Silencioso cada turno** (sin ventana: el efecto se aplica cada turno mientras se cumplan las condiciones). Los eventos
  que se repiten se llaman `…_Repeat`; **Validar** avisa si uno declara la guerra, traspasa regiones o libera un país.
- **La suerte decide**, en el **Tipo** de la elección: cada fila es un resultado con su probabilidad; deben sumar 100 y
  solo pasa uno. El juego no tiene pesos de la IA por elección (30/30/40): así se consiguen resultados al azar. La IA
  elige esa elección al 100 %.
- Condición **Después de…**, en **＋ Añadir al evento**: el evento solo ocurre después de que un país responda otra
  decisión (con una elección concreta o con cualquiera). Solo las ventanas dejan rastro: un evento silencioso no puede
  empezar una cadena. Para «N turnos después», añade también una condición de turno.
- **Paz (ofrecer o forzar)**, con la opción de ceder las regiones conquistadas. Solo ocurre mientras los dos países
  están en guerra; el editor añade esa comprobación y la regla del juego para elegir paz separada o de la alianza.
- **Pedir la paz en todas sus guerras** ofrece la paz en cada guerra del país (sin alianza, a cada enemigo; en una
  alianza, una paz separada en cada guerra) y cada enemigo puede rechazarla. Cuando se firma una paz o cambia una alianza,
  el juego rehace las guerras de esa alianza y las demás ofertas pendientes fallan: para acabar con todas, pon
  **Repetir: Cada turno** y la condición **Un país está en alguna guerra** con el país del evento.
- Las **unidades** pueden aparecer en varias regiones a la vez (Ctrl/Mayús + clic); la **Cantidad** es por región.
- La **agresividad** va de 0 a 30 (el rango del juego). Expansionista cambia las listas de diplomacia de la IA, no a
  quién ataca: para un ataque seguro añade el objetivo IA «Conquistar país» o un efecto «Declarar guerra».
- Los **recursos** empiezan en 1000, y la línea bajo el campo muestra lo que el receptor tiene al empezar (un país grande
  gasta cientos por turno). El donante ya no pierde recursos: el juego no puede comprobar lo que tiene.
- **Investigación (puntos o completar)**: **Completar** termina el proyecto (una acción de depuración del juego;
  **Validar** avisa).
- **Ofrecer alianza (el otro decide)** es una propuesta que el otro país puede rechazar. Marca **Alianza forzada
  (experimental: el otro no decide)** para aliarlos sin respuesta. Usa una acción de depuración del juego (**Validar**
  avisa); en nuestras pruebas la alianza duró 21 turnos en MH1 y en Gold. Si el país de **Propone** ya está en una
  alianza, no pasa nada.
- **Crear o liberar un país**: por defecto lo concede quien tenga la capital histórica del país nuevo. El juego siempre
  alía al país liberado con quien lo concede y le copia la ideología.
- Plantilla **Independencia en el turno N**: desde ese turno, quien tenga la capital histórica libera al país. **sin
  alianza** cancela la alianza en los turnos siguientes, solo si quien la concede no tenía otros aliados; la IA puede
  volver a aliarse. En Gold, **nadie** crea el país sin concedente.
- Plantilla **Al borde de la derrota**: una copia de la ventana de crisis de la URSS para cualquier país. En la ficha de
  una nación, **Crisis al perder la patria** la añade a la crisis del juego al perder la patria (pedir la paz o seguir
  luchando). Los países de la lista compartida del juego no se pueden quitar ahí. Cuando se cumplen sus condiciones, la
  ventana de al borde de la derrota tiene un 25 % de probabilidad cada turno, como la original. La crisis se abre cuando el
  país pierde el control de toda su patria en una guerra y aún conserva otra región, como una colonia; entregar regiones no
  cuenta. Si la lista del juego nombra un país que tu escenario no tiene (The Politics of Appeasement no tiene «Spain»), el
  juego descarta la lista entera: la ficha muestra entonces la casilla sin marcar, y al marcarla la nación pasa a una lista que funciona.

Lo que el juego no permite (ninguna opción del editor lo cambia): elecciones con su propio peso para la IA; liberar un
país sin la alianza ni la copia de la ideología; cambiar la cultura de una región durante la partida; crear un país sin
concedente en MH1; reglas de la IA según la ideología.

### Tu primer cambio de mapa
Los cambios de forma son del regionpack, y todos los escenarios de ese regionpack los comparten. Los escenarios
oficiales, y sus copias, usan `World`. Así que, antes de dibujar, recortar, unificar o eliminar nada, dale a tu
escenario su propia copia del regionpack:
1. Editor de mapa, **grupo Ver**: **Regionpack** muestra el regionpack que editarías, y **Escenario**, tu escenario.
2. **Archivo › Guardar como…** › **Nombre de la copia** › en **Escenarios que pasan a usar la copia** marca **tu**
   escenario (los que no marques siguen en el original) › **Crear copia**.
3. Elige la copia en **Regionpack**, y tu escenario en **Escenario**.
4. Ahora edita (las tareas de abajo), **Guardar**, **Instalar**. El primer **Instalar** pregunta dónde: deja **En el
   regionpack actual «X»**, que ahora es tu copia.

Hazlo **antes** de editar. Si guardas con `World` elegido, el editor pregunta antes: **Guardar como…** (hace la copia,
pero lo que editaste sin guardar se queda en `World` y al elegir la copia se descarta), **Guardar en World igualmente**
o **No guardar**. Si ya tienes cambios ahí, lo seguro es **No guardar**, **Descartar**, hacer la copia como arriba y
repetirlos. **Guardar en World igualmente** cambia `World` en el proyecto del editor, y un guardado que añade o elimina
regiones también reescribe todos los escenarios de la carpeta del juego que usan `World`.

### Mapa: seleccionar regiones y cambiar su forma
- **Modo Ver** › **Seleccionar** y clic en una región: su panel muestra el dueño, los vecinos, **Renombrar región…**,
  **Convertir en región de tierra…** / **Convertir en región de mar**, **Exportar a otro regionpack…** y, en
  **{ } Avanzado**, sumar o restar área desde un GeoJSON o una relación de OSM.
- **Editar forma** › **Modificar**: arrastra nodos; arrastra un borde para crear un nodo; Alt+clic o clic derecho en un
  nodo lo borra. Deja **Topología** activada para que las vecinas acompañen.
- Pulsa **Guardar** para guardar los cambios de forma en el proyecto del editor y luego **Instalar** para llevarlos al
  juego (mira [Guardar, instalar y adecuar](#guardar-instalar-y-adecuar)).

### Dibujar una región nueva
1. **Editar forma**. Si la región nueva sale de una región, selecciona esa región antes.
2. **Crear región**. Haz clic en un borde y mueve el ratón: la línea sigue el borde. Un clic dentro añade nodos.
   **Intro** o un clic en el primer punto termina (la barrita **Dibujar / Cortar** tiene deshacer, rehacer,
   **Terminar** y ✕). Con **Recortar** marcado, el área se quita a las regiones que cubre; sin marcar, solo toma mar y huecos.
3. Se abre la ventana **Nueva región**:
   - **La región nueva es:** **Terrestre** o **Marítima**, y su **Nombre**.
   - **Propietario** (o **➕ Nación nueva…** para crear una nación con su capital) y **Controlador**.
   - **Tipo de región**, si quieres **Crear una ciudad en la región nueva**, y **Países históricos** (por defecto, los de
     la región de origen).
   - **Población**: por defecto la región nueva toma de cada región de origen el mismo % de habitantes que el % de área
     que se le recorta. Puedes cambiarlo por cada región. **Quitar población solo de la región seleccionada: X** está
     marcado cuando tenías X seleccionada: solo X pierde habitantes; las demás regiones que toca el dibujo pierden área
     pero no habitantes. La población total del escenario no cambia.
4. **Aceptar** y luego **Guardar**. La región se escribe en el momento en los escenarios que usan el regionpack (opción
   **Registrar regiones nuevas en los escenarios del regionpack** de **Opciones**). Las ciudades, recursos y unidades que
   quedan dentro pasan a ella.
5. **Instalar** (o **Instalar ahora** cuando el editor lo pregunte). Hasta entonces el juego no carga esos escenarios.

### Recortar, unificar, eliminar, renombrar
- **Recortar**: dibuja sobre una región; **¿Qué hacer con lo recortado?**: **Recortar de** qué región, y luego unirlo a
  una región vecina de tierra o al mar, **Dejarlo vacío (hueco)** o crear una región nueva de tierra o de mar con esa parte.
- **Unificar**: **modo Ver** › **Múltiple**, elige las regiones, **Unificar en** la que se queda, **Unificar…** y
  confirma. Las demás desaparecen del regionpack y de sus escenarios; su área, ciudades, población y unidades pasan a
  ella. Unificar se guarda en el momento (no hay nada que **Guardar**, y con `World` no pregunta antes: unifica solo en
  tu copia). Luego, **Instalar**.
- **Eliminar región…**, en modo Editar forma: elige adónde va su área (vecina, mar, repartida entre vecinas o hueco) y
  **Eliminar**. Se hace al **Guardar**; luego, **Instalar**, como con una región nueva.
- **Renombrar región…**: cambia el nombre en el regionpack y en los escenarios que lo usan. En una región sin identificador
  de texto propio (sidName), el editor fija antes el que usa el juego por defecto, así su nombre visible no se pierde.

### Importar GeoJSON y OpenStreetMap
- Rápido: **Editar forma** › **Importar GeoJSON**: cada contorno pasa a ser una región nueva; el editor pide nombre,
  país, tipo y población.
- Completo: **Archivo › GeoJSON** › **Importar** › **Elegir archivos…** (`.geojson`, `.json`, `.kml`, `.kmz`; regiones y
  puntos como ciudades y unidades) u **O una relación de OpenStreetMap:** (su número o enlace) › **Descargar su contorno**.
  Luego elige **Importar las formas como regiones nuevas**, la **Población de las regiones nuevas** (por el área que toman
  o la del GeoJSON), la **Nación dueña**, si quieres **Reemplazar las regiones existentes**, e **Importar**.
  **Solo como referencia** lo dibuja como guía.
- Las fronteras de país de OSM incluyen las aguas territoriales: desmarca **Puede quitar área de regiones del tipo
  contrario (tierra ↔ mar)** para que el mar conserve su área.
- Exportar: **Archivo › GeoJSON** › **Exportar** › **Exportar .zip** (regiones de tierra y mar, fronteras, ciudades,
  unidades, minerales, naciones).

### Fondo, fronteras y minimapa
- **Imagen de fondo** › **Exportar** el terreno (zona, detalle, PNG/JPG, fronteras en capa aparte), edítalo en un programa
  de imágenes y luego **Importar imagen…**. También **Importar minimapa…** y **Generar minimapa**.
- **Redibujar fronteras** vuelve a pintar las líneas de frontera en el fondo según los contornos de las regiones, en estilo
  **Fronteras MH1** o **Fronteras MH2**. **Restaurar fondo** recupera el terreno del World original donde no hay frontera.
- Todo esto se escribe en el proyecto del editor; el juego lo recibe con **Instalar**.

### Guardar, instalar y adecuar
- **Guardar** (editor de mapa) escribe el proyecto del editor; si el resultado estaría roto, no guarda nada. Si el
  guardado añade, elimina o unifica regiones, también actualiza los escenarios de ese regionpack (mira
  [Cómo se guarda](#cómo-se-guarda-léelo-primero)).
- Guardar en `World` pregunta antes. Mejor haz tu propia copia antes de editar: mira
  [Tu primer cambio de mapa](#tu-primer-cambio-de-mapa).
- **Instalar** copia el proyecto al juego. La primera vez pregunta **¿Dónde guardar los cambios del mapa?**: **En el
  regionpack actual «X»** o **En un regionpack nuevo (copia del actual):** con un nombre y los **Escenarios que pasarán a
  usar el regionpack nuevo:**.
  Luego eliges qué escenarios se actualizan. No instales sobre `World` salvo que quieras cambiar todos los escenarios de World.
- Las regiones de un escenario deben ser exactamente las de su regionpack; si no, el juego dice *Error creating local
  game*. Junto a **Escenario**, el editor de mapa muestra **✓ coincide con el mapa** o un aviso rojo ⚠, con **Adecuar**.
  Adecuar añade y quita regiones según el changelog del regionpack (dueños, población, ciudades y unidades van con la
  tierra). Después, **Guardar escenario**.

### Regionpacks
- **Crear uno desde World u otro regionpack**: cópialo primero y edita la copia, igual que en
  [Tu primer cambio de mapa](#tu-primer-cambio-de-mapa): **Archivo › Guardar como…**, marca tus escenarios en
  **Escenarios que pasan a usar la copia** (sin marcar ninguno, la copia queda solo como respaldo), **Crear copia**, elige
  la copia en **Regionpack**, edita, **Guardar**, **Instalar**. Marca **Copiar también el proyecto del editor** solo para
  llevarte cambios que guardaste pero no instalaste.
- **Mundo ficticio**: **+ Nuevo** junto a **Regionpack** › **Crear regionpack desde cero**: nombre, empezar todo mar,
  vacío o todo tierra (o **Construirlo a partir de un GeoJSON**) y un fondo (color del mar o una imagen). Constrúyelo con
  las herramientas de siempre; **Instalar** cuando tenga al menos una región.
- **Pasar un escenario a otro regionpack**: editor de escenarios › selector **regionpack** de la barra, o **Datos
  generales** › la entrada `Scenario` › **Regionpack (mapa)** › **Usar este regionpack** / **Adecuar según el changelog**,
  o **Compatibilidad con el mapa…** › elige el regionpack › **Aplicar**. Después, **Guardar escenario**.
- **Trasladar un regionpack entre MH1 y Gold** (con los dos juegos instalados): editor de mapa › **⇄ Convertir a Gold**
  (o **⇄ Convertir a MH1**) › marca **Regionpack «X»**, elige el **Nombre en Gold** › **Convertir y escribir en Gold**.
  Convierte lo instalado (los cambios del proyecto sin instalar no van) y nunca sobrescribe. No copies a mano la carpeta de
  un regionpack de un juego al otro: las texturas del terreno son distintas.

### Convertir un escenario entre MH1 y Gold
1. Editor de escenarios, abre el escenario › **Exportar a Gold…** (o **Exportar a MH1…**).
2. En **Convertir escenario**: **Destino**, **Carpeta nueva (en scenarios del destino)**, **Qué fusionar** (se recomienda
   todos los datos compartidos y sprites), **Colores** (pasar a la paleta del destino; desmarcado por defecto),
   **Infraestructura (TransportationLevel)**, **Investigación nueva**, **Evento de partisanos de MH1**,
   **Imágenes (ui/: banderas, retratos…)** y **Regionpack (mapa)** (por defecto convierte también el regionpack si el
   destino no lo tiene o tiene otras regiones).
3. **Convertir**. El original nunca se toca. Luego **Cambiar a Gold y abrir «…»**.
- El **⇄ Convertir a Gold** del editor de mapa puede convertir el escenario y su regionpack a la vez (marca los dos).

Qué probar después de convertir:
1. Lee el resumen entero, no solo la última línea. Tiene una línea **comprobación: N de N bien** y, después, las líneas
   que empiezan por **PROBLEMA (el juego puede no cargarlo)**, luego los avisos y el archivo del informe. Una buena
   conversión da N de N y no tiene ninguna línea PROBLEMA.
2. En el juego de destino: **Validar** da 0 errores y el editor de mapa muestra **✓ coincide con el mapa**.
3. Banderas y retratos propios: si elegiste no copiar las imágenes, se copian igualmente las que citan las tablas `ui`
   del propio escenario, y la comprobación avisa de las entradas de esas tablas cuya imagen falta.
4. Cárgalo en el juego con el [registro del juego](#leer-el-registro-del-juego) activo y juega unos turnos.

### Importar desde otros juegos
Editor de escenarios › **⇪ Importar desde otro juego…**. Crea un **escenario nuevo de MH1** (elige antes **MH1** en
**Juego**) sobre un regionpack especial que tiene que estar instalado en MH1; si solo existe su proyecto del editor, la
ventana ofrece instalarlo. Los archivos del otro juego solo se leen.

| Origen | Regionpack | Qué se trae |
|---|---|---|
| **Making History II** (juego y Workshop) | WorldMoreRegions o WorldMoreRegionsRivers | naciones, dueños, población, terreno, culturas, ciudades, recursos, unidades, guerras, alianzas, la investigación necesaria |
| **Making History: The Great War** / **The Second World War** | WorldTGW si está instalado; si no, WorldMoreRegions(+Rivers) | como MH2; las unidades antiguas pasan al tipo de MH1 más parecido |
| **Hearts of Iron IV** (o un mod que conserve su mapa) | WorldHOI4 | 1936 o 1939: dueños, población, ciudades, capitales, fábricas como IPUs, puertos, recursos, colores, gobiernos, banderas (sin unidades, investigación ni diplomacia) |
| Preset de **Pax Historia** | el del escenario base | el mapa político sobre un escenario de MH1 que eliges |

- Rellena el origen, **Unidades, investigación e IA de** (la plantilla de MH1), **Nombre (carpeta)** y **Nombre visible**,
  y pulsa **Convertir** / **Importar**.
- Pax Historia no tiene exportación: abre el preset en paxhistoria.co, pulsa «Jugar Ahora» hasta ver el mapa, abre la
  consola del navegador (F12), pega el código de **Copiar el código** y pulsa Intro; se descarga `pax_….json`. Elige ese
  archivo y el **Escenario base**. Necesita internet.
- **Europa Universalis IV** no tiene botón: es una herramienta de línea de comandos de la versión de código
  (`tools/eu4_import.py`, mira la guía para LLM) y necesita el regionpack WorldEU4.
- Los escenarios del Workshop son de sus autores: convertirlos para tu uso está bien; publicar el resultado necesita su permiso.
- Para jugar una importación en Gold, conviértela después con **Exportar a Gold…**.

### Modelos 3D
Abre **Editores › Modelos 3D** y elige el **Escenario**.
- **Ver un modelo**: haz clic en él en **Modelos de unidades** (**Solo los propios del escenario** filtra). **Exportar**:
  **glTF (.glb)** (se abre en Blender) u **OBJ (.zip)**.
- **Cambiar una textura**: **Editar textura** › elige la textura › **Exportar PNG** (o **Exportar TGA**), edítala con el
  mismo tamaño › **Importar textura (reemplaza la elegida)…** › **Guardar en el escenario y vincular**. Se acepta otro
  tamaño con las mismas proporciones; otras proporciones se rechazan. No cambies la insignia `*-Decal.tga`: la pone el
  juego según el país.
- **Importar un modelo**: el modelo elegido es la plantilla (se conservan sus nodos, animaciones y las formas de **Conservar**).
  1. En **Importar modelo (malla y huesos)**, elige el archivo: `.glb`, `.gltf` + `.bin`, `.obj` + `.mtl`, `.fbx`, `.nif`,
     `.blend` (necesita Blender instalado) o un `.zip` con el modelo y sus texturas. Con `.obj`, `.gltf`, `.fbx` o un `.nif`
     con texturas externas, elige el modelo **y** sus archivos e imágenes a la vez (Ctrl+clic); si no, se importa sin
     texturas. El editor te dice qué archivos nombra el modelo que no elegiste.
  2. **Ejes del .nif**, **Conservar**, **Mismo tamaño que el modelo de la plantilla** y **Nodo por defecto** si hace falta.
  3. **Vista previa** y luego **Guardar en el escenario y vincular**.
- Al guardar se escribe `<escenario>\ui\art\3D\Custom\<nombre>.nif` con sus texturas al lado como `<nombre>_<n>.tga` (los
  `.png` y `.jpg` se convierten) y el sprite de la unidad apunta ahí. `<nombre>` es el nombre del Sprite en ASCII: sin
  tildes, con los signos cambiados por `_` (y también los espacios en las texturas), de 64 caracteres como mucho y con
  `_2`, `_3`… si el modelo de otra unidad ya lo usa. El nombre de archivo del sprite en el SpriteLib muestra el exacto. Un escenario sin tablas de sprites propias recibe
  antes una copia de las del juego actual. **Guardar SpriteLib** solo hace falta para otros cambios pendientes. Mientras
  una vista previa de importación no esté guardada, no puedes editar texturas.
- Los modelos oficiales llevan las texturas dentro del `.nif`: un `.tga` suelto a su lado no cambia nada. Para cambiarles
  la textura, usa **Editar textura** y guarda.
- ¿Hiciste el modelo en **NifSkope**? Déjalo en la versión 10.2.0.0 (la 10.1.0.0 también sirve), pon a las texturas solo el
  nombre del archivo (`casco.tga`, no `C:\...\casco.tga`, o la unidad sale rosa) y deja la imagen junto al `.nif`. Los
  archivos de juegos más nuevos (p. ej. Civilization IV, 20.0.0.4) no cargan en Making History: impórtalos aquí, sobre un
  modelo del juego.
- Al convertir el escenario a Gold, los modelos y sus texturas van con él.
- Compruébalo: vuelve a cargar la lista de modelos y mira la unidad en el mapa y en combate dentro del juego. Si sale rosa
  o de un solo color, el juego no encontró su textura.

### Validar antes de jugar
- **Editor de escenarios › Validar**: la ventana **Validación** lista errores (lo más probable es que el juego no cargue
  el escenario o se bloquee) primero y luego los avisos; la lista de arriba filtra **Todos / Solo errores / Eventos**. Haz
  clic en uno para abrir su objeto. Los botones de arreglo trabajan en memoria;
  luego **Guardar escenario**:
  - **Arreglar todo**: todos los arreglos automáticos a la vez (capitales, diplomacia, nombres de nación mal escritos,
    valores fuera de rango).
  - **Asignar capital a todas**: naciones rendidas sin capital con la que liberarlas.
  - Diplomacia distinta entre dos países: **Cifra más alta**, la más baja, el promedio o **Completar las que faltan**.
  - **Poner strPlayer en todas las acciones**, reemplazos de nombres de región y de nación, naciones duplicadas,
    miembros de una alianza sin tierra.
  - Eventos que bloquean o se repiten, entre otros: un evento enviado a otros países que la ventana que espera (se
    dispara cada turno), una región devuelta al país que acaba de firmar la paz (la elección falla) y traspasos de
    regiones sin comprobar el dueño de esa región (el mensaje lista las regiones).
- **Editor de mapa › Archivo › Validar**: todo lo que impediría guardar o daría problemas (contornos rotos, regiones
  vacías, nombres repetidos, mares mal marcados, escenarios que no cuadran). **Copiar** copia la lista.
- Busca 0 errores en los dos antes de jugar o compartir.

### Leer el registro del juego
El juego explica los fallos de carga solo en mensajes internos de depuración. Para leerlos:
1. Editor de escenarios › **🩺 Registro del juego…**, o en la ventana Validación **🩺 El juego no lo carga…**.
2. **Empezar a registrar**.
3. Abre el juego desde Steam y carga el escenario hasta que falle. Cierra el juego.
4. Termina el registro: cierra la ventana negra que se abrió (o pulsa Ctrl+C en ella), o pulsa **Terminar el registro**,
   según cómo esté registrando el editor.
5. **Leer el último registro**: el editor explica qué paso falló y cómo arreglarlo.
Los registros quedan en la carpeta de datos, `logs\juego_<fecha>.log`.

### Compartir tu mod
- Qué meter en el zip, desde la carpeta del juego:
  - la carpeta del escenario, `Modern Europe\system\scenarios\<escenario>\` (incluye tus banderas, imágenes y modelos 3D);
  - si el escenario usa un regionpack propio (no `World`), su carpeta `Modern Europe\system\DisplayLibraries\Maps\<regionpack>\`,
    ya instalada (pulsa **Instalar** antes de comprimir).
- Los jugadores descomprimen las dos en los mismos sitios de su juego.
- Si al guardar elegiste **Sustituir los defaults**, tus cambios están en los ScenarioDefaults compartidos del juego, fuera
  de la carpeta del escenario: no viajan en el zip y además cambiaron tus otros escenarios. Para un mod, usa
  **Guardar como escenario nuevo**, que deja esos datos dentro de la carpeta del escenario.
- Los himnos que añades con **♪ Himnos…** son archivos globales del juego, no van en la carpeta del escenario. Para
  compartirlos, añade los archivos que escribió **Instalar**: `Modern Europe\system\UI\sounds\anthem_<país>.wav` y
  `Modern Europe\system\UI\SoundPack.xml`. Tu `SoundPack.xml` sustituye al del jugador, también los himnos que él haya
  añadido. `<país>` es el nombre del país en minúsculas, sin tildes y sin símbolos salvo espacios, `_` y `-`
  («España» → `espana`); la pista en `SoundPack.xml` es `Anthem<nombre sin espacios ni símbolos>`. Un nombre con letras
  no latinas o con tildes, o uno cuyo archivo o pista ya usa otro país (por ejemplo «Congo» y «CONGO»), lleva además
  `_<código de 6 caracteres>` (`anthem_espana_f13d24.wav`), así cada país tiene su propio archivo.
- MH1 y Gold necesitan paquetes distintos: [convierte](#convertir-un-escenario-entre-mh1-y-gold) el escenario (y traslada
  el regionpack) para el otro juego, y prueba cada uno en su juego.
- Pasa antes **Validar** en los dos editores y di en la descripción para qué juego es.

### Comandos del chat con IA (hablar con las naciones CPU)
El chat con IA es un programa aparte (el **CPU AI LLM chat mod**; desde el código, `SP Chat.bat` y `AI Player.bat`
de la raíz del repositorio, que ejecutan `tools\sp_chat.py` y `tools\ai_player.py`; antes del primer uso en un jugador,
ejecuta una vez `python tools\sp_chat_mod.py install` para que aparezca la barra del chat): un LLM
responde en el chat diplomático del juego como los líderes de las naciones CPU. Usa el proveedor y la clave del chat con IA
de los editores. Nombra un país en el chat general y su líder te responde; `/chat @Francia @Italia` abre un chat con esas
naciones (varias palabras: `Reino_Unido`). Las líneas que empiezan por `/` son comandos: se ejecutan en tu ordenador, sin el
LLM.
- **/help** (o **/ayuda**) lista todos los comandos, en varias líneas del chat.
- Un comando que falla responde «Error: …» y los demás comandos del mismo mensaje se ejecutan igual; un comando vacío o
  incompleto responde con su uso, «Uso: …».
- Comandos principales: `/order <país> <orden>` (ese país obedece), `/yesman on|off` (las naciones CPU aceptan todo lo que
  pidas), `/relations improve|reset <país> <país>`, `/relations set <país> <país> <0-1000>`,
  `/advisor military|economy|diplomacy [pregunta]`, `/summit @país @país ...`, `/editor <frase>` (solo con `/yesman on`),
  `/merge <país que se une> <país al que se une>`, y las jugadas de la propia nación CPU (`/declare war`, `/peace`,
  `/alliance join|leave`, `/trade`, `/troops move`, `/proposals`, `/accept`, `/reject`...).
- Herramientas del anfitrión (solo en SP Chat: en una partida de un jugador, o para el anfitrión de una partida
  multijugador alojada con SP Chat): `/surrender <país> <vencedor> [región, ...]`, `/alliance force <país> <país>` e
  `/independence <país> <nación nueva del escenario> [región, ...]`. `/independence` necesita `/yesman on` y
  `event_actions: true` en `%USERPROFILE%\.mheditor\sp_chat.json`.

**Multijugador.** Hay dos formas:
- El anfitrión ejecuta `SP Chat.bat` (SP Chat funciona cuando tú hospedas; no se une a partidas de otros): todos los
  jugadores pueden hablar y negociar con las naciones CPU, pero `/order`,
  `/yesman`, `/relations`, `/ideology`, `/editor`, `/merge`, `/independence`, `/surrender` y `/alliance force` solo obedecen
  al anfitrión, y su `/yesman` solo le favorece a él.
- `AI Player.bat`: un LLM entra en una partida alojada como una nación (con una segunda clave de licencia tuya; ajustes en
  `%USERPROFILE%\.mheditor\ai_player.json`). Sus comandos no dependen del anfitrión, sino de las alianzas. Solo sus
  aliados pueden activar `/yesman`. Mientras ningún aliado lo active, `/parlanchin`, el `/merge` de su nación y sus demás
  comandos que cambian la partida solo obedecen a sus aliados; con `/yesman on`, cualquier jugador puede darlos.
  `/surrender`, `/independence` y `/alliance force` se rechazan (mueven a otras naciones, así que solo existen en SP Chat). `/summit` necesita dos naciones y abre un chat de grupo con ellas.

---

## 4. Problemas frecuentes

**El juego no muestra mi escenario, o dice *Error creating game* / *Error creating local game*.**
- Comprueba que el escenario está en el juego correcto: **Juego** en el editor y **📁 Escenario** muestran dónde está. Un
  escenario de MH1 hay que convertirlo para jugarlo en Gold, y al revés.
- ¿Pulsaste **Guardar escenario**? Hasta entonces los cambios están en memoria. Los cambios de forma del mapa necesitan
  además **Instalar**.
- Dos escenarios con el mismo nombre interno salen como uno. Pasa cuando se copia a mano la carpeta de un escenario dentro
  de `scenarios\`. Saca la copia hecha a mano de `scenarios\` y haz la copia con **＋ Nuevo escenario** › **Basado en**
  «copia de X», que le pone su propio nombre (el conversor también lo hace).
- Las regiones no coinciden con el regionpack: **Adecuar** y luego **Guardar escenario**. Un «⚠ el juego no lo cargará»
  en rojo junto a **Escenario** en el editor de mapa significa que hay regiones guardadas pero sin instalar: **Instalar**.
- Pulsa **Validar** y lee el [registro del juego](#leer-el-registro-del-juego). Si el registro muestra *Error loading area
  map data*, el regionpack del escenario no está instalado en este juego: **Instalar** o trasladarlo, o pasar el
  escenario a otro regionpack.
- MH1 muestra mal las fechas anteriores a 1601: empieza los escenarios en 1601 o después.

**Un turno no termina nunca.**
- **Validar** › **Poner strPlayer en todas las acciones** › **Guardar escenario**.
- Otras causas que Validar también señala: una ventana de decisión sin elecciones, un evento que renombra una región o
  cambia su cultura, una paz sin comprobar que la guerra sigue, transferir regiones antes de firmar la paz.
- Si tu país está en una alianza, puede haber una votación de guerra esperando tu respuesta.

**En Gold no se dibujan las unidades o las ciudades** (o el mapa no tiene colores políticos).
El escenario se copió a Gold a mano. Conviértelo con **Exportar a Gold…**: fusiona las tablas de sprites, copia las que
faltan y arregla las vistas del mapa. Para tus propios modelos, guardarlos en el editor de modelos 3D añade los sprites que falten.

**Faltan texturas.**
- Un modelo 3D importado sale blanco o liso: elige los archivos `.mtl` / `.bin` y las texturas junto con el modelo, o usa
  un `.zip`, y guarda otra vez.
- Una nación no tiene bandera: **Importar bandera…** en su ficha, o **Completar las que faltan**.
- Colores raros o costuras en un mapa del otro juego: se copió la carpeta del regionpack entre MH1 y Gold. Trasládalo con
  **⇄ Convertir a Gold / MH1**.
- El panel de información del editor de modelos y **Validar** avisan de entradas de modelo de unidad que faltan.

**El mapa o el visor 3D salen en blanco.** Cargan sus bibliotecas de dibujo desde internet: conéctate y pulsa
**Editores › Recargar**.

**El juego dice *Invalid License Key*.**
Es un problema del registro de Windows del juego, no de tu escenario. El editor ya no lo arregla (desde la 4.0). Sigue la
[guía de Steam 645617172](https://steamcommunity.com/sharedfiles/filedetails/?id=645617172). Si usas el editor desde el
código: `python tools/licencia_juego.py fix`.

**El editor no encontró mi juego.** Usa **Carpeta de MH1…** / **Carpeta de Gold…** en **Juego**.

**La página se ve antigua después de actualizar.** **Editores › Recargar**, o Ctrl+F5 en el navegador.

**Desde el código, la consola dice «Ya hay un editor abierto en http://localhost:8765…».** Otro editor ya usa ese puerto
y se reutiliza; ciérralo antes si quieres empezar de cero.

**Avisar de un error.** Abre una incidencia en
[github.com/avlopezparra/making-history-1-and-gold-editor/issues](https://github.com/avlopezparra/making-history-1-and-gold-editor/issues)
(o pregunta en [Discord](https://discord.com/invite/gFJyCjWEnr)). Cuenta qué pulsaste y qué esperabas, y adjunta el
registro de diagnóstico (**Créditos / contacto** › **Abrir log** o **Copiar log**), la lista de **Validar** y el registro
del juego si el juego tuvo que ver.

---

## 5. Más ayuda
- **Para asistentes de IA**: el zip de la versión trae `MHEditor\LLM_GUIDE\`. Indica a tu asistente que lea primero
  `LLM_GUIDE\SKILL.md` (en el repositorio: [skill/making-history-modding/SKILL.md](skill/making-history-modding/SKILL.md)).
  Cubre las mismas tareas con herramientas de línea de comandos y la API HTTP del editor.
- Historial de novedades: los `CHANGELOG_*.md` del repositorio.
- Comunidad, noticias y regionpacks: [Discord](https://discord.com/invite/gFJyCjWEnr) y el
  [hub de GameBanana](https://gamebanana.com/games/6530) (botón **GameBanana Hub**).

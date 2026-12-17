"""Texts the server generates for events, AI, terrains and cultures (scenario_events.py) in the editor language.

The code produces Spanish sentences with data (countries, regions, dates…). If the editor is in English (idioma.json,
written by the page's language selector), L() turns them into English before sending them:
- SHAPES: whole sentence with {} holes (the data are translated in turn: «el país que recibe el evento», lists «a; b»);
- PHRASES: fixed chunks substituted inside composite texts (war plans, diplomatic pressure…).
A new sentence in scenario_events.py needs its entry here.
"""
import json
import os
import re
import time

import gamepaths

SHAPES = [
    # ---- nombres y fragmentos
    ('el país que recibe el evento', 'the country receiving the event'), ('un país liberable', 'a liberable country'),
    ('el país liberable', 'the liberable country'), ('todos los países', 'all countries'), ('nada', 'nothing'),
    ('Evento', 'Event'), ('Decisión (ventana)', 'Decision (window)'), ('Disparador de decisión', 'Decision trigger'), ('Punto de decisión', 'Decision point'),
    # ---- condiciones
    ('{} no existe (rendido, sin territorio)', '{} does not exist (surrendered, no territory)'),
    ('{} existe', '{} exists'), ('{} no existe', '{} does not exist'),
    ('{} está rendido (sin territorio)', '{} has surrendered (no territory)'), ('{} no está rendido (sin territorio)', '{} has not surrendered'),
    ('{} no está en ninguna guerra', '{} is not in any war'), ('{} está en alguna guerra', '{} is in some war'),
    ('{} no está en guerra con {}', '{} is not at war with {}'), ('{} está en guerra con {}', '{} is at war with {}'),
    ('{} no está aliado con {}', '{} is not allied with {}'), ('{} está aliado con {}', '{} is allied with {}'),
    ('{} no tiene acceso militar en {}', '{} has no military access in {}'), ('{} tiene acceso militar en {}', '{} has military access in {}'),
    ('{} no posee {}', '{} does not own {}'), ('{} posee {}', '{} owns {}'),
    ('{} no controla {}', '{} does not control {}'), ('{} controla {}', '{} controls {}'),
    ('{} no tiene gobierno {}', '{} does not have a {} government'), ('{} tiene gobierno {}', '{} has a {} government'),
    ('se dispara el evento «{}»', 'the event «{}» fires'), ('se ha respondido la decisión «{}»', 'the decision «{}» has been answered'),
    ('la elección es «{}»', 'the choice is «{}»'), ('quien responde no es {}', 'the one answering is not {}'), ('quien responde es {}', 'the one answering is {}'),
    ('el tratado no es {}', 'the treaty is not {}'), ('el tratado es {}', 'the treaty is {}'),
    ('desde el turno {}', 'from turn {}'), ('después del turno {}', 'after turn {}'), ('antes del turno {}', 'before turn {}'),
    ('hasta el turno {}', 'until turn {}'), ('en el turno {}', 'on turn {}'),
    ('desde el {}', 'from {}'), ('después del {}', 'after {}'), ('antes del {}', 'before {}'), ('hasta el {}', 'until {}'), ('el día {}', 'on {}'),
    ('azar: {} % de probabilidad', 'random: {} % chance'), ('número al azar {} {}', 'random number {} {}'),
    ('puesto de {} en la clasificación {} {}', 'rank of {} {} {}'), ('número de guerras de {} {} {}', 'number of wars of {} {} {}'),
    ('{} tiene países que puede liberar', '{} has countries it can liberate'), ('países liberables {} {}', 'liberable countries {} {}'),
    ('cantidad de {} {} {}', 'number of {} {} {}'), ('NO: {}', 'NOT: {}'),
    ('{} no es {}', '{} is not {}'), ('{} es {}', '{} is {}'),
    # ---- efectos
    ('{} declara la guerra a {}', '{} declares war on {}'), ('{} pone embargo a {}', '{} embargoes {}'),
    ('{} pone sanciones a {}', '{} sanctions {}'), ('{} pone trato favorable a {}', '{} gives favoured trade to {}'),
    ('{} pone comercio normal a {}', '{} restores normal trade with {}'),
    ('{} cambia su ideología a {}', '{} changes its ideology to {}'),
    ('{} recibe {} × {} en {} («{}»)', '{} receives {} × {} in {} («{}»)'),
    ('{} pierde {} de {}', '{} loses {} {}'), ('{} recibe {} de {}', '{} receives {} {}'),
    ('{} concede la independencia a {} (aparece o se libera {})', '{} grants independence to {} ({} appears or is liberated)'),
    ('{} se rinde ante {} (anexión)', '{} surrenders to {} (annexation)'),
    ('la región {} pasa a ser de {}', 'region {} becomes owned by {}'), ('la región {} pasa a estar controlada por {}', 'region {} becomes controlled by {}'),
    ('relación de {} con {} + {}', 'relations of {} with {} + {}'), ('relación de {} con {} − {}', 'relations of {} with {} − {}'),
    ('{} completa la investigación {}', '{} completes the research {}'),
    ('{} suma {} puntos a la investigación {}', '{} adds {} points to the research {}'),
    ('{} resta {} puntos a la investigación {}', '{} removes {} points from the research {}'),
    ('{} traslada su capital a {} ({})', '{} moves its capital to {} ({})'), ('{} pasa a posición {}', '{} switches to position {}'),
    ('agresividad de {} = {}', 'aggressiveness of {} = {}'), ('{} propone un pacto defensivo a {}', '{} proposes a defensive pact to {}'),
    ('{} da acceso militar a {}', '{} grants military access to {}'),
    ('acepta el tratado propuesto', 'accepts the proposed treaty'), ('rechaza el tratado propuesto', 'rejects the proposed treaty'),
    ('se une a la guerra de su alianza', 'joins its alliance\'s war'), ('no se une a la guerra de su alianza', 'does not join its alliance\'s war'),
    ('la población de {} cambia en {}', 'the population of {} changes by {}'), ('{} pasa a estar controlada por {}', '{} becomes controlled by {}'),
    ('la región {} pasa a cultura {} (experimental)', 'region {} switches to culture {} (experimental)'),
    ('para cada uno de «{}»: {}', 'for each of «{}»: {}'), ('propone o firma la paz ({})', 'proposes or signs peace ({})'),
    ('propone un tratado a {}', 'proposes a treaty to {}'), ('propone un tratado', 'proposes a treaty'),
    # ---- disparadores, cadena, ventanas
    ('cada turno en que se cumplan las condiciones, con {} % de probabilidad', 'every turn the conditions are met, with {} % chance'),
    ('cada turno en que se cumplan las condiciones', 'every turn the conditions are met'),
    ('se comprueba hasta el turno {}', 'checked until turn {}'),
    ('cada turno hasta que se responda la decisión «{}»', 'every turn until the decision «{}» is answered'),
    ('hasta que se responda «{}» (se reinicia cada turno)', 'until «{}» is answered (resets every turn)'), ('cuando ocurre: {}', 'when it happens: {}'),
    ('se repite hasta que se responda', 'repeats until answered'), ('lo escucha', 'listens to it'), ('abre la ventana', 'opens the window'),
    ('se activa con', 'is fired by'), ('la abre', 'opens it'), ('evento de origen', 'source event'),
    ('«{}»: {} (la IA elige esta, {} %)', '«{}»: {} (the AI picks this one, {} %)'), ('ventana: {}', 'window: {}'), ('«{}»: {}', '«{}»: {}'),
    ('{} · del escenario', '{} · scenario-specific'),
    # ---- clases de evento
    ('Crisis por perder la patria', 'Crisis from losing the homeland'),
    ('el país pierde regiones de su patria: ventana de crisis (rendirse, seguir luchando…)', 'the country loses homeland regions: crisis window (surrender, keep fighting…)'),
    ('Recuperar la capital original', 'Restore the original capital'),
    ('el país reconquista su capital original: decide si la vuelve a hacer capital', 'the country retakes its original capital: decides whether to make it the capital again'),
    ('Ciudad atacada con bomba atómica', 'City hit by an atomic bomb'),
    ('respuesta de la IA cuando bombardean una de sus ciudades con una bomba atómica', 'AI response when one of its cities is hit by an atomic bomb'),
    ('Estado aliado de la misma ideología', 'Allied state of the same ideology'),
    ('al conquistar la capital histórica de un país liberable, crearlo como aliado con la misma ideología', 'when conquering the historic capital of a liberable country, create it as an ally with the same ideology'),
    ('Unirse a un bando', 'Join a side'), ('un país decide si entra en el Eje, los Aliados o las Potencias Centrales', 'a country decides whether to join the Axis, the Allies or the Central Powers'),
    ('País al borde de la derrota', 'Country near defeat'), ('el país está casi derrotado: rendición, paz separada o seguir', 'the country is almost defeated: surrender, separate peace or continue'),
    ('Liberación de un país', 'Liberation of a country'), ('un país liberado (o por liberar) vuelve a existir', 'a liberated (or to-be-liberated) country exists again'),
    ('Formar un país', 'Form a country'), ('un país que reúne ciertas regiones puede formar otro mayor', 'a country that gathers certain regions can form a bigger one'),
    ('Estado títere', 'Puppet state'), ('crear un estado títere en territorio conquistado', 'create a puppet state on conquered territory'),
    ('Golpe o revuelta', 'Coup or revolt'), ('cambio de gobierno o levantamiento interno', 'change of government or internal uprising'),
    ('Avance en investigación', 'Research breakthrough'), ('puntos extra de investigación', 'extra research points'),
    ('Retraso en investigación', 'Research setback'), ('se pierden puntos de investigación', 'research points are lost'),
    ('Ampliación de producción', 'Production expansion'), ('una mina, pozo o granja produce más', 'a mine, well or farm produces more'),
    ('Moral de los trabajadores', 'Worker morale'), ('sube o baja la producción de las fábricas', 'factory production goes up or down'),
    ('Respuesta a un tratado', 'Treaty response'), ('la IA responde a un tratado propuesto (alianza, paz, comercio, acceso…)', 'the AI answers a proposed treaty (alliance, peace, trade, access…)'),
    ('Unirse a la guerra de la alianza', "Join the alliance's war"), ('un miembro de una alianza decide si entra en la guerra de sus aliados', "an alliance member decides whether to join its allies' war"),
    ('Aviso de paso de tropas', 'Troop passage warning'), ('tropas extranjeras quieren cruzar su territorio', 'foreign troops want to cross its territory'),
    ('Levantamiento partisano', 'Partisan uprising'), ('aparecen partisanos en regiones ocupadas', 'partisans appear in occupied regions'),
    ('Tecnología por año', 'Technology by year'), ('al llegar la fecha todos completan la investigación de ese año', 'when the date arrives everyone completes that year\'s research'),
    ('Declaración de guerra', 'Declaration of war'), ('Embargo / comercio', 'Embargo / trade'), ('Cambio de ideología', 'Ideology change'),
    ('Crear o liberar un país', 'Create or liberate a country'), ('Anexión', 'Annexation'), ('Ayuda de recursos', 'Resource aid'),
    ('Cesión de regiones', 'Region transfer'), ('Unidades nuevas', 'New units'), ('Cambio de cultura', 'Culture change'),
    ('Relaciones diplomáticas', 'Diplomatic relations'), ('Investigación', 'Research'), ('Pacto defensivo', 'Defensive pact'), ('Otro', 'Other'),
    # ---- IA
    ('Si {} ataca a {}, {} ayuda a {} (dinero, armas y, si puede, entra en la guerra)', 'If {} attacks {}, {} helps {} (money, arms and, if it can, joins the war)'),
    ('{} quiere conquistar {}', '{} wants to conquer {}'), ('{} quiere liberar {}', '{} wants to liberate {}'),
    ('{} quiere mantener su independencia frente a {}', '{} wants to keep its independence from {}'),
    ('{} quiere ser militarmente más fuerte que {}', '{} wants to be militarily stronger than {}'), ('{} quiere debilitar a {}', '{} wants to weaken {}'),
    ('{} quiere conseguir las regiones de la lista «{}»', '{} wants the regions of list «{}»'),
    ('{} quiere proteger las regiones de la lista «{}»', '{} wants to protect the regions of list «{}»'),
    ('{} quiere conservar las regiones de la lista «{}»', '{} wants to keep the regions of list «{}»'),
    ('{} quiere liberar las regiones de la lista «{}»', '{} wants to liberate the regions of list «{}»'),
    ('{} quiere aliarse con {}', '{} wants to ally with {}'), ('{} quiere evitar la guerra con {}', '{} wants to avoid war with {}'),
    ('en el primer turno, la unidad {} recibe la orden {} ({})', 'on the first turn, unit {} gets the order {} ({})'),
    ('{} (desactivada)', '{} (disabled)'),
    ('Si {} es invadido en las regiones de «{}», {} reacciona contra el agresor: guerra {}/100, embargo {}/100', 'If {} is invaded in the regions of «{}», {} reacts against the aggressor: war {}/100, embargo {}/100'),
    ('Si {} es invadido, {} reacciona contra el agresor: guerra {}/100, embargo {}/100', 'If {} is invaded, {} reacts against the aggressor: war {}/100, embargo {}/100'),
    ('Si {} entra en guerra, {} reacciona contra el agresor: guerra {}/100, embargo {}/100', 'If {} goes to war, {} reacts against the aggressor: war {}/100, embargo {}/100'),
    ('IA de {}: {}', 'AI of {}: {}'), ('meta de {} cambiada: A = {}, B = {}', 'goal of {} changed: A = {}, B = {}'),
    ('meta quitada', 'goal removed'), ('operación de guerra quitada', 'war operation removed'), ('plan quitado', 'plan removed'), ('reacción quitada', 'reaction removed'),
    # ---- notas y errores
    ('creado sharedDataEvents.xml y registrado en scenario.xml', 'created sharedDataEvents.xml and registered it in scenario.xml'),
    ('evento «{}» añadido (con su ventana «{}»)', 'event «{}» added (with its window «{}»)'), ('quitado {} «{}»', 'removed {} «{}»'),
    ('{}: ahora desde el {}', '{}: now from {}'), ('{}: ahora en el turno {}', '{}: now on turn {}'),
    ('decisión «{}» añadida: un país {} que conquiste la capital histórica de un país liberable podrá crearlo como aliado {}',
     'decision «{}» added: a {} country that conquers the historic capital of a liberable country can create it as a {} ally'),
    ('terreno {} creado (copia de {}) en {}', 'terrain {} created (copy of {}) in {}'), ('terreno {} cambiado', 'terrain {} changed'),
    ('terreno {} quitado', 'terrain {} removed'), ('{} regiones pasan a {}', '{} regions move to {}'),
    ('cultura {} creada en {}', 'culture {} created in {}'), ('cultura {} quitada', 'culture {} removed'), ('{} naciones la tenían', '{} nations had it'),
    ('texto {} = {}', 'text {} = {}'), ('creado game/stringTable.xml', 'created game/stringTable.xml'),
    ('registrado stringTable.xml en game/namespace.xml', 'registered stringTable.xml in game/namespace.xml'),
    ('color de {} = {} guardado en {} (todo el juego)', 'colour of {} = {} saved in {} (whole game)'),
    ('Este juego no tiene el modo de mapa «Terreno» (en MH1 está comentado en UnifiedMapViews.xml): el color no se usa.',
     'This game has no «Terrain» map mode (in MH1 it is commented out in UnifiedMapViews.xml): the colour is not used.'),
    ('Color del modo de mapa «Terreno»: está en {} y vale para todo el juego, no solo para este escenario.',
     'Colour of the «Terrain» map mode: it is in {} and applies to the whole game, not only to this scenario.'),
    ('la región saldría de {} para volver a {}: elige otro país', 'the region would leave {} only to return to {}: choose another country'),
    ('esa región ya cambia de manos en esta elección: el segundo traspaso fallaría («already controls it») y la ventana no se podría cerrar', 'that region already changes hands in this choice: the second transfer would fail («already controls it») and the window could not be closed'),
    ('{} no tiene regiones históricas en manos de {}: la independencia no le daría ninguna región. Añádelas en «Regiones históricas»', '{} has no historic regions held by {}: independence would give it no region. Add them in «Historic regions»'),
    ('{} debe ser un número', '{} must be a number'),
    ('el turno', 'the turn'), ('la probabilidad', 'the chance'), ('la cantidad', 'the amount'), ('los puntos', 'the points'), ('el cambio', 'the change'), ('el IPU', 'the IPU'), ('la elección de la IA', 'the AI choice'), ('el % de la IA', 'the AI %'), ('la cantidad de unidades', 'the number of units'), ('la agresividad', 'the aggressiveness'),
    ('evento {} añadido (embargo de {} a {} en el turno {})', 'event {} added ({} embargoes {} on turn {})'),
    ('evento {} añadido: si {} ataca a {}, {} le declara la guerra ({} % por turno)', 'event {} added: if {} attacks {}, {} declares war on it ({} % per turn)'),
    ('evento {} añadido: si {} ataca a {}, {} le embarga ({} % por turno)', 'event {} added: if {} attacks {}, {} embargoes it ({} % per turn)'),
    ('{}: strPlayer en {} acción(es)', '{}: strPlayer set on {} action(s)'),
    ('elige dos países distintos', 'pick two different countries'),
    ('no existe el país «{}»', 'the country «{}» does not exist'), ('no existe la región «{}»', 'the region «{}» does not exist'),
    ('fecha no válida (MM/DD/AAAA)', 'invalid date (MM/DD/YYYY)'), ('elige la ideología', 'choose the ideology'),
    ('no existe la ideología «{}» en el escenario', 'the ideology «{}» does not exist in the scenario'),
    ('el juego no admite fechas anteriores a 1601', 'the game does not accept dates before 1601'),
    ('la probabilidad debe estar entre 1 y 100 %', 'the chance must be between 1 and 100 %'),
    ('elige la plantilla de unidad', 'choose the unit template'),
    ('la cantidad de unidades debe ser al menos 1', 'the number of units must be at least 1'),
    ('no existe la plantilla de unidad «{}» en el escenario', 'the unit template «{}» does not exist in the scenario'),
    ('no existe el proyecto de investigación «{}» en el escenario', 'the research project «{}» does not exist in the scenario'),
    ('la decisión necesita al menos una elección', 'the decision needs at least one choice'), ('falta un país en el efecto «{}»', 'a country is missing in the effect «{}»'), ('falta elegir un país en la elección {}', 'choose a country in choice {}'),
    ('efecto desconocido: {}', 'unknown effect: {}'), ('elige un país que exista', 'choose an existing country'),
    ('el país no puede reaccionar a sí mismo', 'a country cannot react to itself'), ('la sensibilidad va de 0 a 100', 'the sensitivity goes from 0 to 100'),
    ('ya existe la cultura {}', 'the culture {} already exists'), ('ya existe el terreno {}', 'the terrain {} already exists'),
    ('{} regiones usan {}: elige a qué terreno pasan', '{} regions use {}: choose which terrain they move to'),
    ('{} regiones tienen la cultura {}: elige a cuál pasan', '{} regions have the culture {}: choose which one they move to'),
    ('{} lo usa el juego por defecto: no se puede quitar', '{} is used by the game by default: it cannot be removed'),
    ('nombre interno: letras y números sin espacios (p. ej. Swamp)', 'internal name: letters and digits without spaces (e.g. Swamp)'),
    ('nombre interno: letras, números, espacios o guiones (p. ej. Patagonian)', 'internal name: letters, digits, spaces or hyphens (e.g. Patagonian)'),
    ('color no válido: #RRGGBBAA', 'invalid colour: #RRGGBBAA'), ('este juego no tiene el modo de mapa «Terreno»: el color no se usa', 'this game has no «Terrain» map mode: the colour is not used'),
    ('elige a quién ataca (países o una lista de regiones)', 'choose whom it attacks (countries or a region list)'),
    ('este evento no tiene una condición de fecha o de turno que cambiar', 'this event has no date or turn condition to change'),
    ('la ideología {} ya tiene su decisión de crear un estado aliado ({})', 'the ideology {} already has its decision to create an allied state ({})'),
    ('no se encuentra la decisión {} (ni en el escenario ni en ScenarioDefaults) para copiarla', 'the decision {} was not found (neither in the scenario nor in ScenarioDefaults) to copy it'),
    ('no hay datos de jugador (player{}.xml) para {}', 'there is no player data (player{}.xml) for {}'), ('la meta no tiene su bloque de países', 'the goal has no country block'),
    ('no se puede quitar un {} desde aquí', 'a {} cannot be removed from here'),
    ('ese objeto del evento ya no existe', 'that event object no longer exists'),
    ('no se encuentra la condición o acción que usa {}', 'cannot find the condition or action that uses {}'),
    ('{}: quitadas {} condiciones o acciones que usaban {}', '{}: removed {} conditions or actions that used {}'),
    ('esa condición ya no existe', 'that condition no longer exists'),
    ('quitada la condición «{}»', 'removed the condition «{}»'),
    ('Cambiar por {} (la absorbió)', 'Change to {} (absorbed this region)'),
    ('Cambiar por {} (salió de ella)', 'Change to {} (split off from this region)'),
    ('Cambiar por {}', 'Change to {}'), ('Cambiar por otra región…', 'Change to another region…'),
    ('el escenario no tiene CultureTemplateSet (sharedDataCultureTemplates.xml)', 'the scenario has no CultureTemplateSet (sharedDataCultureTemplates.xml)'),
    ('el escenario no tiene tipos de terreno que copiar', 'the scenario has no terrain types to copy'),
    ('{} y {} ya tienen un acuerdo de acceso militar', '{} and {} already have a military access agreement'),
    ('{} pasa al puerto de {} ({}, mar {})', '{} moves into the port of {} ({}, sea {})'), ('sale del puerto', 'leaves port'),
    ('{} → {}, {} (región {} → {})', '{} → {}, {} (region {} → {})'), ('{}: orientación {}°', '{}: heading {}°'),
    ('solo se pueden mover ejércitos, fuerzas aéreas y flotas', 'only armies, air forces and fleets can be moved'),
    ('solo se pueden mover ciudades, recursos y unidades', 'only cities, resources and units can be moved'),
    ('solo las flotas entran en un puerto', 'only fleets can enter a port'), ('{} no es una ciudad con puerto de {}', '{} is not a port city of {}'),
    ('{} no tiene puerto en {}: una flota en tierra debe estar en una ciudad con puerto de su dueño',
     '{} has no port in {}: a fleet on land must be in a port city of its owner'),
    ('el punto no está en ninguna región de mar del escenario', 'the point is not in any sea region of the scenario'),
    ('{}: un ejército debe estar en una región de tierra', '{}: an army must be in a land region'),
    ('{}: una fuerza aérea debe estar en una región de tierra', '{}: an air force must be in a land region'),
    ('solo ciudades y unidades tienen orientación', 'only cities and units have a heading'),
    ('Si {}: {}', 'If {}: {}'), ('{}: {}', '{}: {}'),
    # ---- effects (first version of each in action_text) and event_add / move_unit warnings
    ('{} propone un pacto de defensa a {}', '{} proposes a defence pact to {}'), ('{} obtiene acceso militar de {}', '{} gets military access from {}'),
    ('cancela el pacto de defensa con {}', 'cancels the defence pact with {}'), ('{} cambia su postura internacional a {}', '{} changes its international stance to {}'),
    ('{} cambia su agresividad a {}', '{} changes its aggressiveness to {}'),
    ('la producción de {} sube {}', 'the production of {} goes up {}'), ('la producción de {} baja {}', 'the production of {} goes down {}'),
    ('{} gana {} IPU', '{} gains {} IPU'), ('{} pierde {} IPU', '{} loses {} IPU'),
    ('{} gana {} puntos en {}', '{} gains {} points in {}'), ('{} pierde {} puntos en {}', '{} loses {} points in {}'),
    ('{} (región {} → {})', '{} (region {} → {})'),
    ('ese efecto no hace nada', 'that effect does nothing'), ('efecto añadido: {}', 'effect added: {}'),
    ('elige al menos un país', 'choose at least one country'), ('elige el país', 'choose the country'),
    ('condición: existen {}', 'condition: {} exist'), ('condición: desde {}', 'condition: from {}'), ('el turno {}', 'turn {}'),
    ('la probabilidad debe ser menor que 100 %', 'the chance must be less than 100 %'),
    ('condición: {} % de probabilidad por turno', 'condition: {} % chance per turn'),
    ('condición: {} y {} no están en guerra', 'condition: {} and {} are not at war'),
    ('condición: {} está en guerra con la alianza de {}', 'condition: {} is at war with the alliance of {}'),
    ('condición: el país del evento está en la alianza de {}', "condition: the event's country is in the alliance of {}"),
    ('condición desconocida: {}', 'unknown condition: {}'),
    ('elige la región (o el país del que sale una al azar)', 'choose the region (or the country a random one comes from)'),
    ('escribe el proyecto de investigación', 'type the research project'),
    ('elige la región y el texto', 'choose the region and the text'), ('elige la región y la ciudad', 'choose the region and the city'),
    ('elige la postura o la agresividad', 'choose the stance or the aggressiveness'), ('ese evento ya no existe', 'that event no longer exists'),
    ('pon una fecha MM/DD/AAAA o un turno', 'enter a date MM/DD/YYYY or a turn'),
    ('el juego no permite cambiar el nombre visible ni la cultura de una región desde un evento: la elección falla y la ventana no se puede cerrar',
     "the game does not allow changing a region's display name or culture from an event: the choice fails and the window cannot be closed"),
    ('alguna reacción ya no existe: recarga la pestaña', 'a reaction no longer exists: reload the tab'),
    ('decisión «{}» añadida: un país {} que conquiste la capital histórica de un país liberable podrá crearlo como aliado {}',
     'decision «{}» added: a {} country that conquers the historic capital of a liberable country can create it as an ally {}'),
    # ---- braxt feedback: choices, «Después de…», peace, repeat, luck, crisis, independence, levels, global AI
    ('{} respondió «{}» (cualquier elección)', '{} answered «{}» (any choice)'),
    ('{} {}respondió «{}» con «{}»', '{} {}answered «{}» with «{}»'),
    ('{}cada {} turnos', '{}every {} turns'),
    ('dado (1–100) {} {}', 'roll (1–100) {} {}'),
    ('{} firma la paz con {} (separada / de su alianza, cede lo conquistado)', '{} makes peace with {} (separate / of its alliance, cedes conquered regions)'),
    ('{} ofrece la paz con {}', '{} offers peace to {}'),
    ('{} y {} quedan aliados (alianza forzada, experimental)', '{} and {} become allies (forced alliance, experimental)'),
    ('aparece {} en {}', '{} appears in {}'),
    ('elige los dos países', 'choose both countries'),
    ('elige ofrecer o forzar la paz', 'choose to offer or force peace'),
    ('la agresividad va de 0 a 30 (el rango del juego)', "aggression goes from 0 to 30 (the game's range)"),
    ('la paz ya devuelve sus regiones a ese país: el traspaso fallaría y la ventana no se podría cerrar. Quita el traspaso', 'the peace already returns its regions to that country: the transfer would fail and the window could not be closed. Remove the transfer'),
    ('a {} no se le restan recursos: el juego puede fallar si no tiene bastantes y no hay forma de comprobarlo; solo {} los recibe', 'no resources are taken from {}: the game can fail if it does not have enough and there is no way to check it; only {} receives them'),
    ("«Pedir la paz en todas sus guerras» solo ofrece la paz y cada enemigo puede rechazarla. Sin alianza, el país la ofrece a cada enemigo; en una alianza, ofrece una paz separada en cada guerra (sus aliados siguen luchando). Al firmarse una paz o cambiar una alianza, el juego rehace las guerras de esa alianza y las ofertas pendientes fallan: para acabar con todas, pon «Repetir: Cada turno» y la condición «Un país está en alguna guerra» con el país del evento", "«Ask for peace in all its wars» only offers peace, and each enemy may refuse it. With no alliance, the country offers it to each enemy; in an alliance, it offers a separate peace in each war (its allies keep fighting). When a peace is signed or an alliance changes, the game rebuilds that alliance's wars and the pending offers fail: to end them all, set «Repeat: Every turn» and the condition «A country is in some war» with the event's country"),
    ('elige el evento', 'choose the event'),
    ('no existe la decisión «{}»', 'the decision «{}» does not exist'),
    ('elige el país que responde la decisión', 'choose the country that answers the decision'),
    ('la decisión «{}» no tiene la elección «{}»', 'the decision «{}» has no choice «{}»'),
    ('la decisión «{}» no tiene elecciones', 'the decision «{}» has no choices'),
    ('condición: después de que {} responda «{}»{}', 'condition: after {} answers «{}»{}'),
    ('falta elegir un país en {}', 'a country is missing in {}'),
    ('el porcentaje', 'the percentage'),
    ('«La suerte decide» necesita al menos dos resultados con porcentajes de 1 o más que sumen 100', '«Luck decides» needs at least two outcomes with percentages of 1 or more adding up to 100'),
    ('la elección {}, resultado {}', 'choice {}, outcome {}'),
    ('repetición no válida (una vez, cada turno, cada N turnos con N de 2 o más, silencioso)', 'invalid repeat (once, every turn, every N turns with N of 2 or more, silent)'),
    ('«La suerte decide» necesita la ventana: no funciona con «Silencioso»', '«Luck decides» needs the window: it does not work with «Silent»'),
    ('un evento silencioso necesita al menos un efecto', 'a silent event needs at least one effect'),
    ('evento silencioso «{}» añadido: se aplica cada turno mientras se cumplan sus condiciones', 'silent event «{}» added: it applies every turn while its conditions are met'),
    ('este evento no tiene ventana con elecciones', 'this event has no window with choices'),
    ('esa decisión es del juego (ScenarioDefaults, compartida con otros escenarios): no se puede cambiar desde aquí', 'that decision belongs to the game (ScenarioDefaults, shared with other scenarios): it cannot be changed from here'),
    ('la ventana no tiene la elección «{}»', 'the window has no choice «{}»'),
    ('es la única elección: una ventana sin elecciones no se puede cerrar y el turno se bloquea', 'it is the only choice: a window without choices cannot be closed and the turn gets stuck'),
    ('elección «{}» quitada de «{}»', 'choice «{}» removed from «{}»'),
    ('un jugador que no responde', 'a player who does not answer'),
    ('{} elige ahora «{}»', '{} now picks «{}»'),
    ('aviso: {} todavía nombra la elección «{}»: corrígelo o quítalo', 'warning: {} still names the choice «{}»: fix or remove it'),
    ('la elección nueva', 'the new choice'),
    ('elección «{}» añadida a «{}»', 'choice «{}» added to «{}»'),
    ('{} no tiene la crisis al perder la patria', '{} does not have the lost-homeland crisis'),
    ('{} está en la lista del juego (ScenarioDefaults, compartida con otros escenarios): no se puede quitar desde este escenario', "{} is in the game's list (ScenarioDefaults, shared with other scenarios): it cannot be removed from this scenario"),
    ('{} ya no tiene la crisis al perder la patria', '{} no longer has the lost-homeland crisis'),
    ('{} ya tiene la crisis al perder la patria', '{} already has the lost-homeland crisis'),
    ('no se encuentra la crisis al perder la patria ({}) ni en el escenario ni en ScenarioDefaults', 'the lost-homeland crisis ({}) was found neither in the scenario nor in ScenarioDefaults'),
    ('no se encuentra la decisión {} en ScenarioDefaults para copiarla', 'the decision {} was not found in ScenarioDefaults to copy it'),
    ('lista propia de la crisis al perder la patria creada ({})', 'own lost-homeland crisis list created ({})'),
    ('{} tendrá la crisis al perder la patria (ofrecer la paz o seguir luchando)', '{} will have the lost-homeland crisis (offer peace or keep fighting)'),
    ('{} ya tiene su evento «al borde de la derrota» ({})', '{} already has its «near defeat» event ({})'),
    ('elige la región de la capital de {}', 'choose the capital region of {}'),
    ('las regiones perdidas', 'the lost regions'),
    ('las regiones que conserva', 'the regions it keeps'),
    ('las regiones deben ser al menos 1 y el % de la IA entre 0 y 100', 'regions must be at least 1 and the AI % between 0 and 100'),
    ('no se encuentra {} (ni en el escenario ni en ScenarioDefaults) para copiarlo', '{} was not found (neither in the scenario nor in ScenarioDefaults) to copy it'),
    ('evento «{}» añadido: {}, sin {} y con {} regiones de su patria perdidas, puede pedir la paz', 'event «{}» added: {}, without {} and with {} homeland regions lost, may ask for peace'),
    ('pon el turno (o la fecha) de la independencia', 'set the turn (or date) of the independence'),
    ('{} no tiene capital histórica (strOriginalCapital): elige su región', '{} has no historic capital (strOriginalCapital): choose its region'),
    ('crear un país sin concedente (ActEstablishCountry) solo existe en Making History Gold', 'creating a country without a grantor (ActEstablishCountry) only exists in Making History Gold'),
    ('«sin alianza» necesita un turno, no una fecha', '«no alliance» needs a turn, not a date'),
    ('evento «{}» añadido: desde {}, quien posea {} concede la independencia a {}', 'event «{}» added: from {}, whoever holds {} grants independence to {}'),
    ('evento «{}» añadido: desde {}, {} se crea en {} sin concedente', 'event «{}» added: from {}, {} is created in {} with no grantor'),
    ('evento «{}» añadido: en los turnos {} a {}, el aliado de {} rompe la alianza (−300 de relaciones); la IA puede volver a aliarse', 'event «{}» added: in turns {} to {}, the ally of {} breaks the alliance (−300 relations); the AI may ally again'),
    ('solo si la alianza es de dos países: si quien la concede ya tenía aliados, no se rompe nada', 'only if the alliance has two countries: if the grantor already had allies, nothing is broken'),
    ('el juego siempre alía al país liberado con quien lo libera y le copia la ideología', 'the game always allies the freed country with its liberator and copies its ideology'),
    ('aviso: la comprobación de este efecto (por ejemplo, que sigan en guerra) vale para toda la ventana: sin ella el evento no aparece', "warning: this effect's check (for example, that they are still at war) applies to the whole window: without it the event does not appear"),
    ('ofrece la paz sin comprobar que la guerra sigue (AccessorIsAtWar): sin guerra el tratado no encuentra la guerra («GetWar unable to find war -1») y la elección falla', 'offers peace without checking that the war is still on (AccessorIsAtWar): without a war the treaty cannot find it («GetWar unable to find war -1») and the choice fails'),
    ('nombra una elección que la decisión no tiene (el evento nunca se cumple o nunca se detiene):', 'names a choice the decision does not have (the event never fires or never stops):'),
    ('el evento se repite a propósito, pero este efecto no se puede repetir sin problemas (guerra, traspaso, independencia…):', 'the event repeats on purpose, but this effect cannot repeat safely (war, transfer, independence…):'),
    ('{} copiado al escenario (el original compartido no se toca); scenario.xml ahora carga la copia', '{} copied into the scenario (the shared original is not touched); scenario.xml now loads the copy'),
    ('el escenario ya tiene un {} que scenario.xml no carga; quítalo o cámbiale el nombre antes de editar', 'the scenario already has a {} that scenario.xml does not load; remove or rename it before editing'),
    ('scenario.xml no carga {}', 'scenario.xml does not load {}'),
    ('«Borrar» en masa no admite objetos {}', 'Mass «Delete» does not accept {} objects'),
    ('«Borrar» en masa necesita una lista de objetos', 'Mass «Delete» needs a list of objects'),
    ('guerra {}: ya no nombra la alianza {}', 'war {}: no longer names the alliance {}'),
    ('{} objetos quitados', '{} objects removed'),
    ('tipo de nivel desconocido: {} (Transportation, Fortification o Agriculture)', 'unknown level kind: {} (Transportation, Fortification or Agriculture)'),
    ('hace falta al menos un nivel (el 0)', 'at least one level (level 0) is needed'),
    ('campo no válido en el nivel {}: {}', 'invalid field in level {}: {}'),
    ('nivel {}: {} debe ser un número entero (valor: {})', 'level {}: {} must be an integer (value: {})'),
    ('el escenario no carga ningún archivo con niveles de {}', 'the scenario loads no file with {} levels'),
    ('{}: {} niveles (0-{})', '{}: {} levels (0-{})'),
    ('AVISO: {} regiones tienen {} ≥ {} (no existe ese nivel): {}', 'WARNING: {} regions have {} ≥ {} (that level does not exist): {}'),
    ('{}: 1 nivel (0)', '{}: 1 level (0)'),
    ('AVISO: 1 región tiene {} ≥ {} (no existe ese nivel): {}', 'WARNING: 1 region has {} ≥ {} (that level does not exist): {}'),
    ('no se pudo leer o escribir {}: ciérralo en otros programas o revisa sus permisos y vuelve a intentarlo', 'could not read or write {}: close it in other programs or check its permissions and try again'),
    ('no se pudo leer o escribir un archivo: ciérralo en otros programas o revisa sus permisos y vuelve a intentarlo', 'could not read or write a file: close it in other programs or check its permissions and try again'),
    ('ese objeto ya no existe', 'that object no longer exists'),
    ('id de objeto no válido: {}', 'invalid object id: {}'), ('falta el id del objeto', 'the object id is missing'),
    # eu4_import.py warnings (command line)
    ('AVISO ciudad {}: {}', 'WARNING city {}: {}'), ('AVISO capital de {}: {}', 'WARNING capital of {}: {}'),
    ('AVISO recurso {} de {}: {}', 'WARNING resource {} of {}: {}'), ('AVISO bandera de {}: {}', 'WARNING flag of {}: {}'),
    ('AVISO naciones: {}', 'WARNING nations: {}'), ('AVISO ejército de {}: {}', 'WARNING army of {}: {}'),
    ('AVISO alianza de {}: {}', 'WARNING alliance of {}: {}'), ('AVISO guerra {}: {}', 'WARNING war {}: {}'),
    ('{} y {} ya están en guerra', '{} and {} are already at war'),
    ('el controlador solo puede ser distinto del propietario si {} y {} están en guerra desde el inicio del escenario: crea antes esa guerra '
     '(selección múltiple de entidades políticas → Guerra inicial)', 'the controller can only differ from the owner if {} and {} are at war from '
     'the start of the scenario: create that war first (multiple selection of political entities → Initial war)'),
    ('no existe el escenario {}','scenario {} does not exist'),
    ('{} no tiene niveles de infraestructura', '{} has no infrastructure levels'),
    ('regla de IA desconocida: {}', 'unknown AI rule: {}'),
    ('{}: debe ser un número entero entre -100000 y 100000 (valor: {})', '{}: must be an integer between -100000 and 100000 (value: {})'),
    ('el bloque necesita al menos dos países', 'the bloc needs at least two countries'),
    ('IA de {}: meta «formar alianza» con {}', 'AI of {}: goal «form an alliance» with {}'),
    ('IA de {}: meta «ayudar a {} en una guerra contra {}»', 'AI of {}: goal «help {} in a war against {}»'),
    ('el bloque ya tenía todas sus metas', 'the bloc already had all its goals'),
    ('Transporte', 'Transportation'), ('Fortificación', 'Fortification'), ('Agricultura', 'Agriculture'),
    ('el objeto {} no es de este escenario: vuelve a cargar la lista', 'object {} does not belong to this scenario: reload the list'),
    ('también se quita {} → {}: la relación inicial es la misma en los dos sentidos', 'also removed {} → {}: the initial relation is the same both ways'),
    ('Duración del turno no válida: tiene que ser un número entero de semanas, 1 o más (con 0, un número negativo o vacío el juego se cuelga al crear la partida)',
     'Invalid turn length: it must be a whole number of weeks, 1 or more (with 0, a negative number or empty the game crashes while creating the match)'),
    # 4.4.2 port (L3): conditions, effects, creator, war trigger, AI weight, remove_part, drop_country
    ("el agresor", "the aggressor"),
    ("el atacado", "the attacked country"),
    ("«{}» es del juego (ScenarioDefaults, compartido con otros escenarios): no se puede cambiar desde aquí", "«{}» belongs to the game (ScenarioDefaults, shared with other scenarios): it can't be changed from here"),
    ("repetición no válida (una vez, cada turno, cada N turnos con N de 2 o más, silencioso, una vez sin ventana)", "invalid repeat (once, every turn, every N turns with N of 2 or more, silent, once without a window)"),
    ("{} {}está en una alianza", "{} {}is in an alliance"),
    ("el turno de inicio", "the start turn"),
    ("el último turno", "the last turn"),
    ("los turnos «desde» y «hasta» deben ser 1 o más, y «hasta» no puede ser anterior a «desde»", "the «from» and «until» turns must be 1 or more, and «until» cannot be before «from»"),
    ("elige quién recibe el evento", "choose who receives the event"),
    ("el agresor y el atacado deben ser distintos", "the aggressor and the attacked country must be different"),
    ("disparador desconocido", "unknown trigger"),
    ("«al declarar la guerra» abre una ventana: no se combina con repeticiones ni con «sin ventana»", "«when war is declared» opens a window: it can't be combined with repeats or with «no window»"),
    ("«una vez sin ventana» necesita un turno, no una fecha", "«once without a window» needs a turn, not a date"),
    ("el peso de la IA", "the AI weight"),
    ("pon un peso de 0 a 100 para cada elección (al menos uno mayor que 0)", "enter a weight from 0 to 100 for each choice (at least one above 0)"),
    ("lo juega una persona", "a human plays it"),
    ("lo juega la IA", "the AI plays it"),
    ("la cantidad de dinero", "the amount of money"),
    ("el dinero solo se puede dar (1 o más); quitarlo está pendiente de una prueba en el juego", "money can only be given (1 or more); taking it away awaits an in-game test"),
    ("no se encuentra la paz en todas las guerras del juego para copiarla", "the game's peace in all wars was not found to copy it"),
    ("no se encuentra la paz en todas las guerras ({}Decision, OfferSurrender) para copiarla", "the peace in all wars ({}Decision, OfferSurrender) was not found to copy it"),
    ("condición: {} {}está en una alianza", "condition: {} {}is in an alliance"),
    ("«antes del turno» necesita un turno de 2 o más", "«before turn» needs a turn of 2 or more"),
    ("condición: solo si lo juega {}", "condition: only if {} plays it"),
    ("aviso: el evento es para todos los países y su efecto nombra un país fijo: se aplica una vez por cada país", "warning: the event is for all countries and its effect names a fixed country: it applies once per country"),
    ("se abre cuando se declara una guerra{}", "opens when a war is declared{}"),
    (", una sola vez", ", only once"),
    ("el peso de la IA solo se puede repartir entre 2 elecciones (esta ventana tiene {})", "the AI weight can only be split between 2 choices (this window has {})"),
    ("solo se pueden quitar condiciones y efectos", "only conditions and effects can be removed"),
    ("eso no es parte de un evento", "that is not part of an event"),
    ("evento sin ventana «{}» añadido: se aplica una vez, en el turno {}", "event without a window «{}» added: it applies once, on turn {}"),
    ("esa condición o efecto ya no existe", "that condition or effect no longer exists"),
    ("esa condición une el disparador con su evento: sin ella la ventana se abriría con cualquier evento", "that condition links the trigger to its event: without it the window would open with any event"),
    ("evento {}: {} ya no lo recibe", "event {}: {} no longer receives it"),
    ("evento {}: quitado (era de {})", "event {}: removed (it belonged to {})"),
    ("«{}» la necesitan las elecciones de esta ventana: no se puede quitar sola", "the choices of this window need «{}»: it can't be removed on its own"),
    ("{}: quitada la condición «{}»", "{}: removed the condition «{}»"),
    ("aviso: {} ya no tiene efectos: no hace nada", "warning: {} has no effects left: it does nothing"),
    ("este evento no tiene «{}» (solo los que se abren al declarar una guerra)", "this event has no «{}» (only those that open when a war is declared)"),
    ("{} recibe {} de dinero", "{} receives {} money"),
    ("{} está en una alianza", "{} is in an alliance"),
    ("{} no está en una alianza", "{} is not in an alliance"),
    ("condición: {} y {} {}son aliados", "condition: {} and {} {}are allies"),
    ("condición: {} y {} son aliados", "condition: {} and {} are allies"),
    ("condición: {} y {} no son aliados", "condition: {} and {} are not allies"),
    ("condición: {} está en una alianza", "condition: {} is in an alliance"),
    ("condición: {} no está en una alianza", "condition: {} is not in an alliance"),
    ("condición: solo si lo juega la IA", "condition: only if the AI plays it"),
    ("condición: solo si lo juega una persona", "condition: only if a human plays it"),
    ("la ventana usa {} sin elegirlo: solo salta cuando ese lado es un país sin alianza (si está en una, el juego declara la guerra a nivel de alianza y no hay un único país)", "the window uses {} without choosing it: it only fires when that side is a country without an alliance (if it is in one, the game declares war at alliance level and there is no single country)"),
    ("se abre cuando se declara una guerra, una sola vez", "opens when a war is declared, only once"),
    ("se abre cuando se declara una guerra, cada vez", "opens when a war is declared, every time"),
    ("se abre cuando se declara una guerra de {}, una sola vez", "opens when {} declares a war, only once"),
    ("se abre cuando se declara una guerra de {}, cada vez", "opens when {} declares a war, every time"),
    ("se abre cuando se declara una guerra contra {}, una sola vez", "opens when war is declared on {}, only once"),
    ("se abre cuando se declara una guerra contra {}, cada vez", "opens when war is declared on {}, every time"),
    ("se abre cuando se declara una guerra de {} contra {}, una sola vez", "opens when {} declares war on {}, only once"),
    ("se abre cuando se declara una guerra de {} contra {}, cada vez", "opens when {} declares war on {}, every time"),
    (", cada vez", ", every time"),
    ("la IA elige «{}» el {} % de las veces y «{}» el resto", "the AI picks «{}» {} % of the time and «{}» the rest"),
    ("esa condición lee {}, que usan otras condiciones o efectos del evento: sin ella fallarían (la ventana no se podría cerrar y el turno no acabaría)", "that condition reads {}, which other conditions or effects of the event use: without it they would fail (the window could not be closed and the turn would never end)"),
    ("aviso: era la comprobación de un efecto; sin ella el efecto se aplica aunque no se cumpla y puede fallar (la ventana no se podría cerrar)", "warning: it was an effect's check; without it the effect applies even when it does not hold and may fail (the window could not be closed)"),
    ("{}: quitado «{}»", "{}: removed «{}»"),
    # «＋ Añadir» notes of the new conditions (whole, so the «condición:» prefix is translated too)
    ("condición: {} y {} están en guerra", "condition: {} and {} are at war"),
    ("condición: {} no está en ninguna guerra", "condition: {} is not in any war"),
    ("condición: {} está en alguna guerra", "condition: {} is in some war"),
    ("condición: {} tiene gobierno {}", "condition: {} has a {} government"),
    ("condición: {} no tiene gobierno {}", "condition: {} does not have a {} government"),
    ("condición: {} posee {}", "condition: {} owns {}"), ("condición: {} no posee {}", "condition: {} does not own {}"),
    ("condición: {} controla {}", "condition: {} controls {}"), ("condición: {} no controla {}", "condition: {} does not control {}"),
    ("condición: antes del turno {}", "condition: before turn {}"),
    ("elige la ideología ({})", "choose the ideology ({})"), ("elige la región", "choose the region"),
    # «cada N turnos» without «no »: '{}cada {} turnos' needs a non-empty first hole
    ("cada {} turnos", "every {} turns"), ("no cada {} turnos", "not every {} turns"),
    # peace actions (action_text): «Pedir la paz en todas sus guerras» and the game's near-defeat copy
    ("{} ofrece la paz ({})", "{} offers peace ({})"), ("{} firma la paz ({})", "{} signs peace ({})"),
    ("{} ofrece la paz con {} ({})", "{} offers peace to {} ({})"), ("{} firma la paz con {} ({})", "{} signs peace with {} ({})"),
    ("separada", "separate"), ("de su alianza", "of its alliance"),
    ("separada, cede lo conquistado", "separate, cedes what it conquered"), ("de su alianza, cede lo conquistado", "of its alliance, cedes what it conquered"),
    ("(si {}) {}", "(if {}) {}"), ("cantidad de {} {} {}", "number of {} {} {}"),     # effects with their own condition (describe)
    ("elige un solo país en {}", "choose a single country in {}"),
    ("pon el inicio una sola vez: «desde el turno» o la fecha o el turno del evento", "set the start only once: «from turn» or the event's date or turn"),
    ("esta ventana tiene «La suerte decide»: la IA siempre elige esa elección y su peso no se puede cambiar", "this window has «Luck decides»: the AI always picks that choice and its weight can't be changed"),
    ("«{}» es el reparto de «La suerte decide»: sin él se aplicarían todos los resultados a la vez", "«{}» is the split of «Luck decides»: without it every outcome would apply at once"),
    ("esa condición elige qué guerra abre la ventana (quién la declara o a quién): sin ella se abriría con cualquier guerra", "that condition picks which war opens the window (who declares it or on whom): without it the window would open with any war"),
]
# fixed chunks inside composite sentences (war plans, diplomatic pressure, event lists)
PHRASES = [
    ('Cambiar por otra región…', 'Change to another region…'), ('Quitar esa condición o acción', 'Remove that condition or action'),
    ('Quitar esa condición', 'Remove that condition'),        # before ' o ': it would cut «condición o acción» first
    (' ataca las regiones de ', ' attacks the regions of '), (' ataca a ', ' attacks '), (' (regiones de ', ' (regions of '),
    (' cuando ', ' when '), (' esté en guerra con ', ' is at war with '), (', desde el ', ', from '), (' hasta el ', ' until '),
    (', después de la operación ', ', after the operation '), (' (mientras tanto no busca otras guerras)', ' (meanwhile it seeks no other wars)'),
    ('Cuando ', 'When '), (' presiona a ', ' presses '), (' para que se unan a su bando (', ' to join its side ('), (' tratados cada ', ' treaties every '),
    (' turnos', ' turns'), (' % de declararles la guerra si no', ' % of declaring war on them otherwise'),
    (' (desde el ', ' (from '), (' (turno ', ' (turn '), (' pone embargo a ', ' embargoes '), (' declara la guerra a ', ' declares war on '),
    (' está en guerra con ', ' is at war with '), (' (desactivada)', ' (disabled)'), ('el país que recibe el evento', 'the country receiving the event'),
    ('un país liberable', 'a liberable country'),     ('el país liberable', 'the liberable country'), (' o ', ' or '), (' y ', ' and '),
]
AI_PICK = ' (la IA elige esta, %s %%)'
# Russian targets of SHAPES / PHRASES / AI_PICK (missing ones fall back to English); {0} {1}… where the order changes
RU = {
    'el país que recibe el evento': 'страна-получатель события', 'un país liberable': 'освобождаемая страна',
    'el país liberable': 'освобождаемая страна', 'todos los países': 'все страны', 'nada': 'ничего',
    'Evento': 'Событие', 'Decisión (ventana)': 'Решение (окно)', 'Disparador de decisión': 'Триггер решения', 'Punto de decisión': 'Точка решения',
    '{} no existe (rendido, sin territorio)': '{} не существует (капитулировала, без территории)',
    '{} existe': '{} существует', '{} no existe': '{} не существует',
    '{} está rendido (sin territorio)': '{} капитулировала (без территории)', '{} no está rendido (sin territorio)': '{} не капитулировала',
    '{} no está en ninguna guerra': '{} не участвует ни в одной войне', '{} está en alguna guerra': '{} участвует в войне',
    '{} no está en guerra con {}': '{} не воюет с {}', '{} está en guerra con {}': '{} воюет с {}',
    '{} no está aliado con {}': '{} не в союзе с {}', '{} está aliado con {}': '{} в союзе с {}',
    '{} no tiene acceso militar en {}': '{} не имеет военного доступа в {}', '{} tiene acceso militar en {}': '{} имеет военный доступ в {}',
    '{} no posee {}': '{} не владеет {}', '{} posee {}': '{} владеет {}',
    '{} no controla {}': '{} не контролирует {}', '{} controla {}': '{} контролирует {}',
    '{} no tiene gobierno {}': '{} не имеет правительства {}', '{} tiene gobierno {}': '{} имеет правительство {}',
    'se dispara el evento «{}»': 'срабатывает событие «{}»', 'se ha respondido la decisión «{}»': 'получен ответ на решение «{}»',
    'la elección es «{}»': 'выбран вариант «{}»', 'quien responde no es {}': 'отвечает не {}', 'quien responde es {}': 'отвечает {}',
    'el tratado no es {}': 'договор — не {}', 'el tratado es {}': 'договор — {}',
    'desde el turno {}': 'с хода {}', 'después del turno {}': 'после хода {}', 'antes del turno {}': 'раньше хода {}',
    'hasta el turno {}': 'до хода {}', 'en el turno {}': 'на ходу {}',
    'desde el {}': 'с {}', 'después del {}': 'после {}', 'antes del {}': 'до {}', 'hasta el {}': 'по {}', 'el día {}': 'в день {}',
    'azar: {} % de probabilidad': 'случайно: вероятность {} %', 'número al azar {} {}': 'случайное число {} {}',
    'puesto de {} en la clasificación {} {}': 'место {} в рейтинге {} {}', 'número de guerras de {} {} {}': 'число войн {} {} {}',
    '{} tiene países que puede liberar': '{} может освободить другие страны', 'países liberables {} {}': 'освобождаемые страны {} {}',
    'cantidad de {} {} {}': 'количество {} {} {}', 'NO: {}': 'НЕ: {}',
    '{} no es {}': '{} — не {}', '{} es {}': '{} — {}',
    '{} declara la guerra a {}': '{} объявляет войну {}', '{} pone embargo a {}': '{} вводит эмбарго против {}',
    '{} pone sanciones a {}': '{} вводит санкции против {}', '{} pone trato favorable a {}': '{} предоставляет льготную торговлю {}',
    '{} pone comercio normal a {}': '{} восстанавливает обычную торговлю с {}',
    '{} cambia su ideología a {}': '{} меняет идеологию на {}',
    '{} recibe {} × {} en {} («{}»)': '{} получает {} × {} в {} («{}»)',
    '{} pierde {} de {}': '{} теряет {} {}', '{} recibe {} de {}': '{} получает {} {}',
    '{} concede la independencia a {} (aparece o se libera {})': '{} предоставляет независимость {} (появляется или освобождается {})',
    '{} se rinde ante {} (anexión)': '{} капитулирует перед {} (аннексия)',
    'la región {} pasa a ser de {}': 'регион {} переходит к {}', 'la región {} pasa a estar controlada por {}': 'регион {} переходит под контроль {}',
    'relación de {} con {} + {}': 'отношения {} с {} + {}', 'relación de {} con {} − {}': 'отношения {} с {} − {}',
    '{} completa la investigación {}': '{} завершает исследование {}',
    '{} suma {} puntos a la investigación {}': '{} добавляет {} очков к исследованию {}',
    '{} resta {} puntos a la investigación {}': '{} отнимает {} очков у исследования {}',
    '{} traslada su capital a {} ({})': '{} переносит столицу в {} ({})', '{} pasa a posición {}': '{} переходит на позицию {}',
    'agresividad de {} = {}': 'агрессивность {} = {}', '{} propone un pacto defensivo a {}': '{} предлагает оборонительный пакт {}',
    '{} da acceso militar a {}': '{} предоставляет военный доступ {}',
    'acepta el tratado propuesto': 'принимает предложенный договор', 'rechaza el tratado propuesto': 'отклоняет предложенный договор',
    'se une a la guerra de su alianza': 'вступает в войну своего союза', 'no se une a la guerra de su alianza': 'не вступает в войну своего союза',
    'la población de {} cambia en {}': 'население {} меняется на {}', '{} pasa a estar controlada por {}': '{} переходит под контроль {}',
    'la región {} pasa a cultura {} (experimental)': 'регион {} переходит на культуру {} (экспериментально)',
    'para cada uno de «{}»: {}': 'для каждого из «{}»: {}', 'propone o firma la paz ({})': 'предлагает или подписывает мир ({})',
    'propone un tratado a {}': 'предлагает договор {}', 'propone un tratado': 'предлагает договор',
    'cada turno en que se cumplan las condiciones, con {} % de probabilidad': 'каждый ход, когда выполнены условия, с вероятностью {} %',
    'cada turno en que se cumplan las condiciones': 'каждый ход, когда выполнены условия',
    'se comprueba hasta el turno {}': 'проверяется до хода {}',
    'cada turno hasta que se responda la decisión «{}»': 'каждый ход, пока нет ответа на решение «{}»',
    'hasta que se responda «{}» (se reinicia cada turno)': 'пока нет ответа на «{}» (сбрасывается каждый ход)', 'cuando ocurre: {}': 'когда происходит: {}',
    'se repite hasta que se responda': 'повторяется, пока нет ответа', 'lo escucha': 'слушает его', 'abre la ventana': 'открывает окно',
    'se activa con': 'запускается от', 'la abre': 'открывает его', 'evento de origen': 'исходное событие',
    '«{}»: {} (la IA elige esta, {} %)': '«{}»: {} (ИИ выбирает этот вариант, {} %)', 'ventana: {}': 'окно: {}', '«{}»: {}': '«{}»: {}',
    '{} · del escenario': '{} · из сценария',
    'Crisis por perder la patria': 'Кризис из-за потери родины',
    'el país pierde regiones de su patria: ventana de crisis (rendirse, seguir luchando…)': 'страна теряет регионы своей родины: окно кризиса (капитулировать, продолжать борьбу…)',
    'Recuperar la capital original': 'Возврат исходной столицы',
    'el país reconquista su capital original: decide si la vuelve a hacer capital': 'страна отвоёвывает исходную столицу: решает, сделать ли её снова столицей',
    'Ciudad atacada con bomba atómica': 'Атомный удар по городу',
    'respuesta de la IA cuando bombardean una de sus ciudades con una bomba atómica': 'реакция ИИ на атомный удар по одному из его городов',
    'Estado aliado de la misma ideología': 'Союзное государство той же идеологии',
    'al conquistar la capital histórica de un país liberable, crearlo como aliado con la misma ideología': 'при захвате исторической столицы освобождаемой страны создать её как союзника той же идеологии',
    'Unirse a un bando': 'Присоединение к блоку', 'un país decide si entra en el Eje, los Aliados o las Potencias Centrales': 'страна решает, вступить ли в Ось, к Союзникам или к Центральным державам',
    'País al borde de la derrota': 'Страна на грани поражения', 'el país está casi derrotado: rendición, paz separada o seguir': 'страна почти разгромлена: капитуляция, сепаратный мир или продолжение войны',
    'Liberación de un país': 'Освобождение страны', 'un país liberado (o por liberar) vuelve a existir': 'освобождённая (или ещё не освобождённая) страна снова существует',
    'Formar un país': 'Образование страны', 'un país que reúne ciertas regiones puede formar otro mayor': 'страна, собравшая определённые регионы, может образовать более крупную',
    'Estado títere': 'Марионеточное государство', 'crear un estado títere en territorio conquistado': 'создать марионеточное государство на захваченной территории',
    'Golpe o revuelta': 'Переворот или восстание', 'cambio de gobierno o levantamiento interno': 'смена правительства или внутреннее восстание',
    'Avance en investigación': 'Прорыв в исследованиях', 'puntos extra de investigación': 'дополнительные очки исследований',
    'Retraso en investigación': 'Отставание в исследованиях', 'se pierden puntos de investigación': 'теряются очки исследований',
    'Ampliación de producción': 'Расширение производства', 'una mina, pozo o granja produce más': 'шахта, скважина или ферма производит больше',
    'Moral de los trabajadores': 'Моральный дух рабочих', 'sube o baja la producción de las fábricas': 'производство фабрик растёт или падает',
    'Respuesta a un tratado': 'Ответ на договор', 'la IA responde a un tratado propuesto (alianza, paz, comercio, acceso…)': 'ИИ отвечает на предложенный договор (союз, мир, торговля, доступ…)',
    'Unirse a la guerra de la alianza': 'Вступление в войну союза', 'un miembro de una alianza decide si entra en la guerra de sus aliados': 'член союза решает, вступать ли в войну своих союзников',
    'Aviso de paso de tropas': 'Предупреждение о проходе войск', 'tropas extranjeras quieren cruzar su territorio': 'иностранные войска хотят пройти через её территорию',
    'Levantamiento partisano': 'Партизанское восстание', 'aparecen partisanos en regiones ocupadas': 'в оккупированных регионах появляются партизаны',
    'Tecnología por año': 'Технологии по годам', 'al llegar la fecha todos completan la investigación de ese año': 'в указанную дату все завершают исследования этого года',
    'Declaración de guerra': 'Объявление войны', 'Embargo / comercio': 'Эмбарго / торговля', 'Cambio de ideología': 'Смена идеологии',
    'Crear o liberar un país': 'Создание или освобождение страны', 'Anexión': 'Аннексия', 'Ayuda de recursos': 'Помощь ресурсами',
    'Cesión de regiones': 'Передача регионов', 'Unidades nuevas': 'Новые подразделения', 'Cambio de cultura': 'Смена культуры',
    'Relaciones diplomáticas': 'Дипломатические отношения', 'Investigación': 'Исследования', 'Pacto defensivo': 'Оборонительный пакт', 'Otro': 'Другое',
    'Si {} ataca a {}, {} ayuda a {} (dinero, armas y, si puede, entra en la guerra)': 'Если {} нападёт на {}, {} помогает {} (деньгами, оружием и, если может, вступает в войну)',
    '{} quiere conquistar {}': '{} хочет завоевать {}', '{} quiere liberar {}': '{} хочет освободить {}',
    '{} quiere mantener su independencia frente a {}': '{} хочет сохранить независимость от {}',
    '{} quiere ser militarmente más fuerte que {}': '{} хочет превзойти {} в военной силе', '{} quiere debilitar a {}': '{} хочет ослабить {}',
    '{} quiere conseguir las regiones de la lista «{}»': '{} хочет получить регионы из списка «{}»',
    '{} quiere proteger las regiones de la lista «{}»': '{} хочет защитить регионы из списка «{}»',
    '{} quiere conservar las regiones de la lista «{}»': '{} хочет удержать регионы из списка «{}»',
    '{} quiere liberar las regiones de la lista «{}»': '{} хочет освободить регионы из списка «{}»',
    '{} quiere aliarse con {}': '{} хочет вступить в союз с {}', '{} quiere evitar la guerra con {}': '{} хочет избежать войны с {}',
    'en el primer turno, la unidad {} recibe la orden {} ({})': 'на первом ходу подразделение {} получает приказ {} ({})',
    '{} (desactivada)': '{} (отключено)',
    'Si {} es invadido en las regiones de «{}», {} reacciona contra el agresor: guerra {}/100, embargo {}/100': 'Если на {} нападут в регионах «{}», {} реагирует против агрессора: война {}/100, эмбарго {}/100',
    'Si {} es invadido, {} reacciona contra el agresor: guerra {}/100, embargo {}/100': 'Если на {} нападут, {} реагирует против агрессора: война {}/100, эмбарго {}/100',
    'Si {} entra en guerra, {} reacciona contra el agresor: guerra {}/100, embargo {}/100': 'Если {} вступит в войну, {} реагирует против агрессора: война {}/100, эмбарго {}/100',
    'IA de {}: {}': 'ИИ {}: {}', 'meta de {} cambiada: A = {}, B = {}': 'цель {} изменена: A = {}, B = {}',
    'meta quitada': 'цель удалена', 'operación de guerra quitada': 'военная операция удалена', 'plan quitado': 'план удалён', 'reacción quitada': 'реакция удалена',
    'creado sharedDataEvents.xml y registrado en scenario.xml': 'создан sharedDataEvents.xml и зарегистрирован в scenario.xml',
    'evento «{}» añadido (con su ventana «{}»)': 'событие «{}» добавлено (с окном «{}»)', 'quitado {} «{}»': 'удалено: {} «{}»',
    '{}: ahora desde el {}': '{}: теперь с {}', '{}: ahora en el turno {}': '{}: теперь на ходу {}',
    'decisión «{}» añadida: un país {} que conquiste la capital histórica de un país liberable podrá crearlo como aliado {}':
        'решение «{}» добавлено: страна ({}), захватившая историческую столицу освобождаемой страны, сможет создать её как союзника ({})',
    'terreno {} creado (copia de {}) en {}': 'местность {} создана (копия {}) в {}', 'terreno {} cambiado': 'местность {} изменена',
    'terreno {} quitado': 'местность {} удалена', '{} regiones pasan a {}': 'регионов переведено на {1}: {0}',
    'cultura {} creada en {}': 'культура {} создана в {}', 'cultura {} quitada': 'культура {} удалена', '{} naciones la tenían': 'наций, у которых она была: {}',
    'texto {} = {}': 'текст {} = {}', 'creado game/stringTable.xml': 'создан game/stringTable.xml',
    'registrado stringTable.xml en game/namespace.xml': 'stringTable.xml зарегистрирован в game/namespace.xml',
    'color de {} = {} guardado en {} (todo el juego)': 'цвет {} = {} сохранён в {} (для всей игры)',
    'Este juego no tiene el modo de mapa «Terreno» (en MH1 está comentado en UnifiedMapViews.xml): el color no se usa.':
        'В этой игре нет режима карты «Terrain» (в MH1 он закомментирован в UnifiedMapViews.xml): цвет не используется.',
    'Color del modo de mapa «Terreno»: está en {} y vale para todo el juego, no solo para este escenario.':
        'Цвет режима карты «Terrain»: хранится в {} и действует для всей игры, а не только для этого сценария.',
    'la región saldría de {} para volver a {}: elige otro país': 'регион ушёл бы от {} только для того, чтобы вернуться к {}: выберите другую страну',
    'esa región ya cambia de manos en esta elección: el segundo traspaso fallaría («already controls it») y la ventana no se podría cerrar':
        'этот регион уже меняет владельца в этом варианте: вторая передача не сработала бы («already controls it»), и окно нельзя было бы закрыть',
    '{} no tiene regiones históricas en manos de {}: la independencia no le daría ninguna región. Añádelas en «Regiones históricas»':
        '{} не имеет исторических регионов во владении {}: независимость не дала бы ей ни одного региона. Добавьте их в «Исторические регионы»',
    '{} debe ser un número': '{}: должно быть числом',
    'el turno': 'ход', 'la probabilidad': 'вероятность', 'la cantidad': 'количество', 'los puntos': 'очки', 'el cambio': 'изменение', 'el IPU': 'IPU',
    'la elección de la IA': 'выбор ИИ', 'el % de la IA': '% ИИ', 'la cantidad de unidades': 'количество подразделений', 'la agresividad': 'агрессивность',
    'evento {} añadido (embargo de {} a {} en el turno {})': 'событие {} добавлено ({} вводит эмбарго против {} на ходу {})',
    'evento {} añadido: si {} ataca a {}, {} le declara la guerra ({} % por turno)': 'событие {} добавлено: если {} нападёт на {}, {} объявит ему войну ({} % за ход)',
    'evento {} añadido: si {} ataca a {}, {} le embarga ({} % por turno)': 'событие {} добавлено: если {} нападёт на {}, {} введёт против него эмбарго ({} % за ход)',
    '{}: strPlayer en {} acción(es)': '{}: strPlayer задан в действиях: {}',
    'elige dos países distintos': 'выберите две разные страны',
    'no existe el país «{}»': 'страны «{}» не существует', 'no existe la región «{}»': 'региона «{}» не существует',
    'fecha no válida (MM/DD/AAAA)': 'неверная дата (ММ/ДД/ГГГГ)', 'elige la ideología': 'выберите идеологию',
    'no existe la ideología «{}» en el escenario': 'в сценарии нет идеологии «{}»',
    'el juego no admite fechas anteriores a 1601': 'игра не поддерживает даты раньше 1601 года',
    'la probabilidad debe estar entre 1 y 100 %': 'вероятность должна быть от 1 до 100 %',
    'elige la plantilla de unidad': 'выберите шаблон подразделения',
    'la cantidad de unidades debe ser al menos 1': 'количество подразделений должно быть не меньше 1',
    'no existe la plantilla de unidad «{}» en el escenario': 'в сценарии нет шаблона подразделения «{}»',
    'no existe el proyecto de investigación «{}» en el escenario': 'в сценарии нет исследовательского проекта «{}»',
    'la decisión necesita al menos una elección': 'решению нужен хотя бы один вариант', 'falta un país en el efecto «{}»': 'в эффекте «{}» не указана страна',
    'falta elegir un país en la elección {}': 'выберите страну в варианте {}',
    'efecto desconocido: {}': 'неизвестный эффект: {}', 'elige un país que exista': 'выберите существующую страну',
    'el país no puede reaccionar a sí mismo': 'страна не может реагировать на саму себя', 'la sensibilidad va de 0 a 100': 'чувствительность — от 0 до 100',
    'ya existe la cultura {}': 'культура {} уже существует', 'ya existe el terreno {}': 'местность {} уже существует',
    '{} regiones usan {}: elige a qué terreno pasan': 'регионов с местностью {1}: {0}. Выберите, на какую местность их перевести',
    '{} regiones tienen la cultura {}: elige a cuál pasan': 'регионов с культурой {1}: {0}. Выберите, на какую культуру их перевести',
    '{} lo usa el juego por defecto: no se puede quitar': '{} используется игрой по умолчанию: удалить нельзя',
    'nombre interno: letras y números sin espacios (p. ej. Swamp)': 'внутреннее имя: буквы и цифры без пробелов (например, Swamp)',
    'nombre interno: letras, números, espacios o guiones (p. ej. Patagonian)': 'внутреннее имя: буквы, цифры, пробелы или дефисы (например, Patagonian)',
    'color no válido: #RRGGBBAA': 'неверный цвет: #RRGGBBAA', 'este juego no tiene el modo de mapa «Terreno»: el color no se usa': 'в этой игре нет режима карты «Terrain»: цвет не используется',
    'elige a quién ataca (países o una lista de regiones)': 'выберите цель атаки (страны или список регионов)',
    'este evento no tiene una condición de fecha o de turno que cambiar': 'у этого события нет условия по дате или ходу, которое можно изменить',
    'la ideología {} ya tiene su decisión de crear un estado aliado ({})': 'у идеологии {} уже есть решение о создании союзного государства ({})',
    'no se encuentra la decisión {} (ni en el escenario ni en ScenarioDefaults) para copiarla': 'решение {} не найдено ни в сценарии, ни в ScenarioDefaults: копировать нечего',
    'no hay datos de jugador (player{}.xml) para {}': 'нет данных игрока (player{}.xml) для {}', 'la meta no tiene su bloque de países': 'у цели нет блока стран',
    'no se puede quitar un {} desde aquí': '{} нельзя удалить отсюда',
    'ese objeto del evento ya no existe': 'этого объекта события больше нет',
    'no se encuentra la condición o acción que usa {}': 'не найдено условие или действие, использующее {}',
    '{}: quitadas {} condiciones o acciones que usaban {}': '{0}: удалено условий или действий, использовавших {2}: {1}',
    'esa condición ya no existe': 'этого условия больше нет',
    'quitada la condición «{}»': 'условие «{}» удалено',
    'Cambiar por {} (la absorbió)': 'Заменить на {} (поглотил этот регион)',
    'Cambiar por {} (salió de ella)': 'Заменить на {} (выделился из этого региона)',
    'Cambiar por {}': 'Заменить на {}', 'Cambiar por otra región…': 'Заменить на другой регион…',
    'el escenario no tiene CultureTemplateSet (sharedDataCultureTemplates.xml)': 'в сценарии нет CultureTemplateSet (sharedDataCultureTemplates.xml)',
    'el escenario no tiene tipos de terreno que copiar': 'в сценарии нет типов местности для копирования',
    '{} y {} ya tienen un acuerdo de acceso militar': 'у {} и {} уже есть соглашение о военном доступе',
    '{} pasa al puerto de {} ({}, mar {})': '{} входит в порт {} ({}, море {})', 'sale del puerto': 'выходит из порта',
    '{} → {}, {} (región {} → {})': '{} → {}, {} (регион {} → {})', '{}: orientación {}°': '{}: направление {}°',
    'solo se pueden mover ejércitos, fuerzas aéreas y flotas': 'перемещать можно только армии, авиацию и флоты',
    'solo se pueden mover ciudades, recursos y unidades': 'перемещать можно только города, ресурсы и подразделения',
    'solo las flotas entran en un puerto': 'в порт могут входить только флоты', '{} no es una ciudad con puerto de {}': '{} — не портовый город страны {}',
    '{} no tiene puerto en {}: una flota en tierra debe estar en una ciudad con puerto de su dueño':
        '{} не имеет порта в {}: флот на суше должен стоять в портовом городе своего владельца',
    'el punto no está en ninguna región de mar del escenario': 'точка не находится ни в одном морском регионе сценария',
    '{}: un ejército debe estar en una región de tierra': '{}: армия должна находиться в сухопутном регионе',
    '{}: una fuerza aérea debe estar en una región de tierra': '{}: авиация должна находиться в сухопутном регионе',
    'solo ciudades y unidades tienen orientación': 'направление есть только у городов и подразделений',
    'Si {}: {}': 'Если {}: {}', '{}: {}': '{}: {}',
    '{} propone un pacto de defensa a {}': '{} предлагает оборонительный пакт {}', '{} obtiene acceso militar de {}': '{} получает военный доступ от {}',
    'cancela el pacto de defensa con {}': 'расторгает оборонительный пакт с {}', '{} cambia su postura internacional a {}': '{} меняет международную позицию на {}',
    '{} cambia su agresividad a {}': '{} меняет агрессивность на {}',
    'la producción de {} sube {}': 'производство {} растёт на {}', 'la producción de {} baja {}': 'производство {} падает на {}',
    '{} gana {} IPU': '{} получает {} IPU', '{} pierde {} IPU': '{} теряет {} IPU',
    '{} gana {} puntos en {}': '{} получает {} очков в {}', '{} pierde {} puntos en {}': '{} теряет {} очков в {}',
    '{} (región {} → {})': '{} (регион {} → {})',
    'ese efecto no hace nada': 'этот эффект ничего не делает', 'efecto añadido: {}': 'эффект добавлен: {}',
    'elige al menos un país': 'выберите хотя бы одну страну', 'elige el país': 'выберите страну',
    'condición: existen {}': 'условие: существуют {}', 'condición: desde {}': 'условие: с {}', 'el turno {}': 'ход {}',
    'la probabilidad debe ser menor que 100 %': 'вероятность должна быть меньше 100 %',
    'condición: {} % de probabilidad por turno': 'условие: вероятность {} % за ход',
    'condición: {} y {} no están en guerra': 'условие: {} и {} не воюют',
    'condición: {} está en guerra con la alianza de {}': 'условие: {} воюет с союзом {}',
    'condición: el país del evento está en la alianza de {}': 'условие: страна события состоит в союзе {}',
    'condición desconocida: {}': 'неизвестное условие: {}',
    'elige la región (o el país del que sale una al azar)': 'выберите регион (или страну, из которой он берётся случайно)',
    'escribe el proyecto de investigación': 'введите исследовательский проект',
    'elige la región y el texto': 'выберите регион и текст', 'elige la región y la ciudad': 'выберите регион и город',
    'elige la postura o la agresividad': 'выберите позицию или агрессивность', 'ese evento ya no existe': 'этого события больше нет',
    'pon una fecha MM/DD/AAAA o un turno': 'укажите дату ММ/ДД/ГГГГ или ход',
    'el juego no permite cambiar el nombre visible ni la cultura de una región desde un evento: la elección falla y la ventana no se puede cerrar':
        'игра не позволяет менять отображаемое имя или культуру региона из события: выбор не срабатывает, и окно нельзя закрыть',
    'alguna reacción ya no existe: recarga la pestaña': 'какой-то реакции больше нет: перезагрузите вкладку',
    # braxt feedback
    '{} respondió «{}» (cualquier elección)': '{} ответил(а) на «{}» (любой вариант)',
    '{} {}respondió «{}» con «{}»': '{} {}ответил(а) на «{}» вариантом «{}»',
    '{}cada {} turnos': '{}каждые {} ходов',
    'dado (1–100) {} {}': 'бросок (1–100) {} {}',
    '{} firma la paz con {} (separada / de su alianza, cede lo conquistado)': '{} заключает мир с {} (сепаратный / союзный, отдаёт захваченное)',
    '{} ofrece la paz con {}': '{} предлагает мир {}',
    '{} y {} quedan aliados (alianza forzada, experimental)': '{} и {} становятся союзниками (принудительный союз, экспериментально)',
    'aparece {} en {}': '{} появляется в {}',
    'elige los dos países': 'выбери обе страны',
    'elige ofrecer o forzar la paz': 'выбери: предложить или навязать мир',
    'la agresividad va de 0 a 30 (el rango del juego)': 'агрессивность от 0 до 30 (диапазон игры)',
    'la paz ya devuelve sus regiones a ese país: el traspaso fallaría y la ventana no se podría cerrar. Quita el traspaso': 'мир уже возвращает этой стране её регионы: передача не сработает, и окно нельзя будет закрыть. Убери передачу',
    'a {} no se le restan recursos: el juego puede fallar si no tiene bastantes y no hay forma de comprobarlo; solo {} los recibe': 'у {} ресурсы не списываются: игра может дать сбой, если их не хватит, а проверить это нельзя; ресурсы получает только {}',
    "«Pedir la paz en todas sus guerras» solo ofrece la paz y cada enemigo puede rechazarla. Sin alianza, el país la ofrece a cada enemigo; en una alianza, ofrece una paz separada en cada guerra (sus aliados siguen luchando). Al firmarse una paz o cambiar una alianza, el juego rehace las guerras de esa alianza y las ofertas pendientes fallan: para acabar con todas, pon «Repetir: Cada turno» y la condición «Un país está en alguna guerra» con el país del evento": "«Просить мира во всех своих войнах» лишь предлагает мир, и каждый враг может отказаться. Без союза страна предлагает мир каждому врагу; в союзе — сепаратный мир в каждой войне (союзники продолжают воевать). Когда подписан мир или меняется союз, игра перестраивает войны этого союза, и ожидающие предложения не срабатывают: чтобы закончить все войны, выберите «Повтор: Каждый ход» и условие «Страна участвует в войне» для страны события",
    'elige el evento': 'выбери событие',
    'no existe la decisión «{}»': 'нет решения «{}»',
    'elige el país que responde la decisión': 'выбери страну, которая отвечает на решение',
    'la decisión «{}» no tiene la elección «{}»': 'в решении «{}» нет варианта «{}»',
    'la decisión «{}» no tiene elecciones': 'в решении «{}» нет вариантов',
    'condición: después de que {} responda «{}»{}': 'условие: после того как {} ответит на «{}»{}',
    'falta elegir un país en {}': 'не выбрана страна в {}',
    'el porcentaje': 'процент',
    '«La suerte decide» necesita al menos dos resultados con porcentajes de 1 o más que sumen 100': '«Решает случай» требует не менее двух исходов с процентами от 1, в сумме 100',
    'la elección {}, resultado {}': 'вариант {}, исход {}',
    'repetición no válida (una vez, cada turno, cada N turnos con N de 2 o más, silencioso)': 'недопустимый повтор (один раз, каждый ход, каждые N ходов при N от 2, тихо)',
    '«La suerte decide» necesita la ventana: no funciona con «Silencioso»': '«Решает случай» требует окна: с «Тихо» не работает',
    'un evento silencioso necesita al menos un efecto': 'тихому событию нужен хотя бы один эффект',
    'evento silencioso «{}» añadido: se aplica cada turno mientras se cumplan sus condiciones': 'тихое событие «{}» добавлено: срабатывает каждый ход, пока выполнены условия',
    'este evento no tiene ventana con elecciones': 'у этого события нет окна с вариантами',
    'esa decisión es del juego (ScenarioDefaults, compartida con otros escenarios): no se puede cambiar desde aquí': 'это решение принадлежит игре (ScenarioDefaults, общее с другими сценариями): его нельзя изменить отсюда',
    'la ventana no tiene la elección «{}»': 'в окне нет варианта «{}»',
    'es la única elección: una ventana sin elecciones no se puede cerrar y el turno se bloquea': 'это единственный вариант: окно без вариантов нельзя закрыть, и ход застревает',
    'elección «{}» quitada de «{}»': 'вариант «{}» убран из «{}»',
    'un jugador que no responde': 'игрок, который не отвечает',
    '{} elige ahora «{}»': '{} теперь выбирает «{}»',
    'aviso: {} todavía nombra la elección «{}»: corrígelo o quítalo': 'предупреждение: {} всё ещё ссылается на вариант «{}»: исправь или убери',
    'la elección nueva': 'новый вариант',
    'elección «{}» añadida a «{}»': 'вариант «{}» добавлен в «{}»',
    '{} no tiene la crisis al perder la patria': '{} не имеет кризиса при потере родины',
    '{} está en la lista del juego (ScenarioDefaults, compartida con otros escenarios): no se puede quitar desde este escenario': '{} в списке игры (ScenarioDefaults, общий с другими сценариями): из этого сценария не убрать',
    '{} ya no tiene la crisis al perder la patria': '{} больше не имеет кризиса при потере родины',
    '{} ya tiene la crisis al perder la patria': '{} уже имеет кризис при потере родины',
    'no se encuentra la crisis al perder la patria ({}) ni en el escenario ni en ScenarioDefaults': 'кризис при потере родины ({}) не найден ни в сценарии, ни в ScenarioDefaults',
    'no se encuentra la decisión {} en ScenarioDefaults para copiarla': 'решение {} не найдено в ScenarioDefaults для копирования',
    'lista propia de la crisis al perder la patria creada ({})': 'создан собственный список кризиса при потере родины ({})',
    '{} tendrá la crisis al perder la patria (ofrecer la paz o seguir luchando)': '{} получит кризис при потере родины (предложить мир или сражаться дальше)',
    '{} ya tiene su evento «al borde de la derrota» ({})': '{} уже имеет своё событие «на грани поражения» ({})',
    'elige la región de la capital de {}': 'выбери регион столицы {}',
    'las regiones perdidas': 'потерянные регионы',
    'las regiones que conserva': 'сохраняемые регионы',
    'las regiones deben ser al menos 1 y el % de la IA entre 0 y 100': 'регионов должно быть не меньше 1, а % ИИ от 0 до 100',
    'no se encuentra {} (ni en el escenario ni en ScenarioDefaults) para copiarlo': '{} не найден (ни в сценарии, ни в ScenarioDefaults) для копирования',
    'evento «{}» añadido: {}, sin {} y con {} regiones de su patria perdidas, puede pedir la paz': 'событие «{}» добавлено: {}, без {} и потеряв {} регионов родины, может просить мира',
    'pon el turno (o la fecha) de la independencia': 'укажи ход (или дату) независимости',
    '{} no tiene capital histórica (strOriginalCapital): elige su región': '{} не имеет исторической столицы (strOriginalCapital): выбери её регион',
    'crear un país sin concedente (ActEstablishCountry) solo existe en Making History Gold': 'создание страны без освободителя (ActEstablishCountry) есть только в Making History Gold',
    '«sin alianza» necesita un turno, no una fecha': '«без союза» требует ход, а не дату',
    'evento «{}» añadido: desde {}, quien posea {} concede la independencia a {}': 'событие «{}» добавлено: с {} владелец {} даёт независимость {}',
    'evento «{}» añadido: desde {}, {} se crea en {} sin concedente': 'событие «{}» добавлено: с {} страна {} создаётся в {} без освободителя',
    'evento «{}» añadido: en los turnos {} a {}, el aliado de {} rompe la alianza (−300 de relaciones); la IA puede volver a aliarse': 'событие «{}» добавлено: на ходах {}–{} союзник {} расторгает союз (−300 к отношениям); ИИ может снова заключить союз',
    'solo si la alianza es de dos países: si quien la concede ya tenía aliados, no se rompe nada': 'только если в союзе две страны: если у освободителя уже были союзники, ничего не расторгается',
    'el juego siempre alía al país liberado con quien lo libera y le copia la ideología': 'игра всегда заключает союз освобождённой страны с освободителем и копирует его идеологию',
    'aviso: la comprobación de este efecto (por ejemplo, que sigan en guerra) vale para toda la ventana: sin ella el evento no aparece': 'предупреждение: проверка этого эффекта (например, что война идёт) действует на всё окно: без неё событие не появится',
    'ofrece la paz sin comprobar que la guerra sigue (AccessorIsAtWar): sin guerra el tratado no encuentra la guerra («GetWar unable to find war -1») y la elección falla': 'предлагает мир, не проверяя, что война продолжается (AccessorIsAtWar): без войны договор её не находит («GetWar unable to find war -1»), и вариант не срабатывает',
    'nombra una elección que la decisión no tiene (el evento nunca se cumple o nunca se detiene):': 'ссылается на вариант, которого нет в решении (событие никогда не сработает или никогда не остановится):',
    'el evento se repite a propósito, pero este efecto no se puede repetir sin problemas (guerra, traspaso, independencia…):': 'событие повторяется намеренно, но этот эффект нельзя безопасно повторять (война, передача, независимость…):',
    '{} copiado al escenario (el original compartido no se toca); scenario.xml ahora carga la copia': '{} скопирован в сценарий (общий оригинал не меняется); scenario.xml теперь загружает копию',
    'el escenario ya tiene un {} que scenario.xml no carga; quítalo o cámbiale el nombre antes de editar': 'в сценарии уже есть {}, который scenario.xml не загружает; убери или переименуй его перед правкой',
    'scenario.xml no carga {}': 'scenario.xml не загружает {}',
    '«Borrar» en masa no admite objetos {}': 'Массовое «Удалить» не принимает объекты {}',
    '«Borrar» en masa necesita una lista de objetos': 'Массовому «Удалить» нужен список объектов',
    'guerra {}: ya no nombra la alianza {}': 'война {}: больше не ссылается на союз {}',
    '{} objetos quitados': 'убрано объектов: {}',
    'tipo de nivel desconocido: {} (Transportation, Fortification o Agriculture)': 'неизвестный тип уровня: {} (Transportation, Fortification или Agriculture)',
    'hace falta al menos un nivel (el 0)': 'нужен хотя бы один уровень (0)',
    'campo no válido en el nivel {}: {}': 'недопустимое поле на уровне {}: {}',
    'nivel {}: {} debe ser un número entero (valor: {})': 'уровень {}: {} должно быть целым числом (значение: {})',
    'el escenario no carga ningún archivo con niveles de {}': 'сценарий не загружает ни одного файла с уровнями {}',
    '{}: {} niveles (0-{})': '{0}: уровни 0-{2} (всего {1})',
    'AVISO: {} regiones tienen {} ≥ {} (no existe ese nivel): {}': 'ПРЕДУПРЕЖДЕНИЕ: регионов: {}, где {} ≥ {} (такого уровня нет): {}',
    '{}: 1 nivel (0)': '{}: один уровень (0)',
    'AVISO: 1 región tiene {} ≥ {} (no existe ese nivel): {}': 'ПРЕДУПРЕЖДЕНИЕ: у 1 региона {} ≥ {} (такого уровня нет): {}',
    'no se pudo leer o escribir {}: ciérralo en otros programas o revisa sus permisos y vuelve a intentarlo': 'не удалось прочитать или записать {}: закройте его в других программах или проверьте права доступа и повторите попытку',
    'no se pudo leer o escribir un archivo: ciérralo en otros programas o revisa sus permisos y vuelve a intentarlo': 'не удалось прочитать или записать файл: закройте его в других программах или проверьте права доступа и повторите попытку',
    'ese objeto ya no existe': 'этот объект больше не существует',
    'id de objeto no válido: {}': 'недопустимый id объекта: {}', 'falta el id del objeto': 'не указан id объекта',
    'AVISO ciudad {}: {}': 'ПРЕДУПРЕЖДЕНИЕ, город {}: {}', 'AVISO capital de {}: {}': 'ПРЕДУПРЕЖДЕНИЕ, столица {}: {}',
    'AVISO recurso {} de {}: {}': 'ПРЕДУПРЕЖДЕНИЕ, ресурс {} в {}: {}', 'AVISO bandera de {}: {}': 'ПРЕДУПРЕЖДЕНИЕ, флаг {}: {}',
    'AVISO naciones: {}': 'ПРЕДУПРЕЖДЕНИЕ, нации: {}', 'AVISO ejército de {}: {}': 'ПРЕДУПРЕЖДЕНИЕ, армия {}: {}',
    'AVISO alianza de {}: {}': 'ПРЕДУПРЕЖДЕНИЕ, альянс {}: {}', 'AVISO guerra {}: {}': 'ПРЕДУПРЕЖДЕНИЕ, война {}: {}',
    '{} y {} ya están en guerra': '{} и {} уже воюют',
    'el controlador solo puede ser distinto del propietario si {} y {} están en guerra desde el inicio del escenario: crea antes esa guerra '
    '(selección múltiple de entidades políticas → Guerra inicial)': 'контролёр может отличаться от владельца только если {} и {} находятся '
    'в состоянии войны с начала сценария: сначала создайте эту войну (множественный выбор политических образований → Начальная война)',
    'no existe el escenario {}': 'сценарий {} не существует',
    '{} no tiene niveles de infraestructura': '{} не имеет уровней инфраструктуры',
    'regla de IA desconocida: {}': 'неизвестное правило ИИ: {}',
    '{}: debe ser un número entero entre -100000 y 100000 (valor: {})': '{}: должно быть целым числом от -100000 до 100000 (значение: {})',
    'el bloque necesita al menos dos países': 'в блоке должно быть не меньше двух стран',
    'IA de {}: meta «formar alianza» con {}': 'ИИ {}: цель «создать союз» с {}',
    'IA de {}: meta «ayudar a {} en una guerra contra {}»': 'ИИ {}: цель «помочь {} в войне против {}»',
    'el bloque ya tenía todas sus metas': 'у блока уже были все цели',
    'Transporte': 'Транспорт', 'Fortificación': 'Укрепление', 'Agricultura': 'Сельское хозяйство',
    'el objeto {} no es de este escenario: vuelve a cargar la lista': 'объект {} не относится к этому сценарию: перезагрузи список',
    'también se quita {} → {}: la relación inicial es la misma en los dos sentidos': 'также удалено {} → {}: начальные отношения одинаковы в обе стороны',
    'aviso: {}': 'предупреждение: {}', 'error: {}': 'ошибка: {}',      # LINT_LEVELS
    'Duración del turno no válida: tiene que ser un número entero de semanas, 1 o más (con 0, un número negativo o vacío el juego se cuelga al crear la partida)':
        'Недопустимая длительность хода: нужно целое число недель, 1 или больше (при 0, отрицательном или пустом значении игра падает при создании партии)',
    "el agresor": "агрессор",
    "el atacado": "атакованная страна",
    "«{}» es del juego (ScenarioDefaults, compartido con otros escenarios): no se puede cambiar desde aquí": "«{}» принадлежит игре (ScenarioDefaults, общий с другими сценариями): его нельзя изменить отсюда",
    "repetición no válida (una vez, cada turno, cada N turnos con N de 2 o más, silencioso, una vez sin ventana)": "недопустимое повторение (один раз, каждый ход, каждые N ходов при N от 2, тихо, один раз без окна)",
    "{} {}está en una alianza": "{} {}состоит в союзе",
    "el turno de inicio": "начальный ход",
    "el último turno": "последний ход",
    "los turnos «desde» y «hasta» deben ser 1 o más, y «hasta» no puede ser anterior a «desde»": "ходы «с» и «до» должны быть 1 или больше, и «до» не может быть раньше «с»",
    "elige quién recibe el evento": "выбери, кто получает событие",
    "el agresor y el atacado deben ser distintos": "агрессор и атакованная страна должны различаться",
    "disparador desconocido": "неизвестный триггер",
    "«al declarar la guerra» abre una ventana: no se combina con repeticiones ni con «sin ventana»": "«при объявлении войны» открывает окно: это нельзя сочетать с повторениями или с «без окна»",
    "«una vez sin ventana» necesita un turno, no una fecha": "«один раз без окна» требует ход, а не дату",
    "el peso de la IA": "вес ИИ",
    "pon un peso de 0 a 100 para cada elección (al menos uno mayor que 0)": "укажи вес от 0 до 100 для каждого варианта (хотя бы один больше 0)",
    "lo juega una persona": "играет человек",
    "lo juega la IA": "играет ИИ",
    "la cantidad de dinero": "сумма денег",
    "el dinero solo se puede dar (1 o más); quitarlo está pendiente de una prueba en el juego": "деньги можно только дать (1 или больше); отнимать их можно будет после проверки в игре",
    "no se encuentra la paz en todas las guerras del juego para copiarla": "игровой мир во всех войнах не найден для копирования",
    "no se encuentra la paz en todas las guerras ({}Decision, OfferSurrender) para copiarla": "мир во всех войнах ({}Decision, OfferSurrender) не найден для копирования",
    "condición: {} {}está en una alianza": "условие: {} {}состоит в союзе",
    "«antes del turno» necesita un turno de 2 o más": "«раньше хода» требует ход 2 или больше",
    "condición: solo si lo juega {}": "условие: только если играет {}",
    "aviso: el evento es para todos los países y su efecto nombra un país fijo: se aplica una vez por cada país": "предупреждение: событие для всех стран, а его эффект называет конкретную страну: он применяется по разу для каждой страны",
    "se abre cuando se declara una guerra{}": "открывается при объявлении войны{}",
    ", una sola vez": ", только один раз",
    "el peso de la IA solo se puede repartir entre 2 elecciones (esta ventana tiene {})": "вес ИИ можно распределить только между 2 вариантами (в этом окне их {})",
    "solo se pueden quitar condiciones y efectos": "удалять можно только условия и эффекты",
    "eso no es parte de un evento": "это не часть события",
    "evento sin ventana «{}» añadido: se aplica una vez, en el turno {}": "событие без окна «{}» добавлено: применяется один раз, на ходу {}",
    "esa condición o efecto ya no existe": "этого условия или эффекта больше нет",
    "esa condición une el disparador con su evento: sin ella la ventana se abriría con cualquier evento": "это условие связывает триггер с его событием: без него окно открывалось бы при любом событии",
    "evento {}: {} ya no lo recibe": "событие {}: {} его больше не получает",
    "evento {}: quitado (era de {})": "событие {}: удалено (принадлежало {})",
    "«{}» la necesitan las elecciones de esta ventana: no se puede quitar sola": "«{}» нужно вариантам этого окна: его нельзя удалить отдельно",
    "{}: quitada la condición «{}»": "{}: удалено условие «{}»",
    "aviso: {} ya no tiene efectos: no hace nada": "предупреждение: у {} больше нет эффектов: оно ничего не делает",
    "este evento no tiene «{}» (solo los que se abren al declarar una guerra)": "у этого события нет «{}» (только у тех, что открываются при объявлении войны)",
    "{} recibe {} de dinero": "{} получает {} денег",
    "{} está en una alianza": "{} состоит в союзе",
    "{} no está en una alianza": "{} не состоит в союзе",
    "condición: {} y {} {}son aliados": "условие: {} и {} {}союзники",
    "condición: {} y {} son aliados": "условие: {} и {} — союзники",
    "condición: {} y {} no son aliados": "условие: {} и {} не союзники",
    "condición: {} está en una alianza": "условие: {} состоит в союзе",
    "condición: {} no está en una alianza": "условие: {} не состоит в союзе",
    "condición: solo si lo juega la IA": "условие: только если играет ИИ",
    "condición: solo si lo juega una persona": "условие: только если играет человек",
    "la ventana usa {} sin elegirlo: solo salta cuando ese lado es un país sin alianza (si está en una, el juego declara la guerra a nivel de alianza y no hay un único país)": "окно использует {}, не выбрав его: оно срабатывает, только если эта сторона — страна без союза (если она в союзе, игра объявляет войну на уровне союза и единой страны нет)",
    "se abre cuando se declara una guerra, una sola vez": "открывается при объявлении войны, только один раз",
    "se abre cuando se declara una guerra, cada vez": "открывается при объявлении войны, каждый раз",
    "se abre cuando se declara una guerra de {}, una sola vez": "открывается, когда {} объявляет войну, только один раз",
    "se abre cuando se declara una guerra de {}, cada vez": "открывается, когда {} объявляет войну, каждый раз",
    "se abre cuando se declara una guerra contra {}, una sola vez": "открывается при объявлении войны {}, только один раз",
    "se abre cuando se declara una guerra contra {}, cada vez": "открывается при объявлении войны {}, каждый раз",
    "se abre cuando se declara una guerra de {} contra {}, una sola vez": "открывается, когда {} объявляет войну {}, только один раз",
    "se abre cuando se declara una guerra de {} contra {}, cada vez": "открывается, когда {} объявляет войну {}, каждый раз",
    ", cada vez": ", каждый раз",
    "la IA elige «{}» el {} % de las veces y «{}» el resto": "ИИ выбирает «{}» в {} % случаев, а «{}» — в остальных",
    "esa condición lee {}, que usan otras condiciones o efectos del evento: sin ella fallarían (la ventana no se podría cerrar y el turno no acabaría)": "это условие читает {}, которые используют другие условия или эффекты события: без него они не сработают (окно нельзя будет закрыть, и ход не закончится)",
    "aviso: era la comprobación de un efecto; sin ella el efecto se aplica aunque no se cumpla y puede fallar (la ventana no se podría cerrar)": "предупреждение: это была проверка эффекта; без неё эффект применяется, даже если условие не выполнено, и может не сработать (окно нельзя будет закрыть)",
    "{}: quitado «{}»": "{}: удалено «{}»",
    "condición: {} y {} están en guerra": "условие: {} и {} воюют",
    "condición: {} no está en ninguna guerra": "условие: {} не участвует ни в одной войне",
    "condición: {} está en alguna guerra": "условие: {} участвует в войне",
    "condición: {} tiene gobierno {}": "условие: {} имеет правительство {}",
    "condición: {} no tiene gobierno {}": "условие: {} не имеет правительства {}",
    "condición: {} posee {}": "условие: {} владеет {}", "condición: {} no posee {}": "условие: {} не владеет {}",
    "condición: {} controla {}": "условие: {} контролирует {}", "condición: {} no controla {}": "условие: {} не контролирует {}",
    "condición: antes del turno {}": "условие: раньше хода {}",
    "elige la ideología ({})": "выберите идеологию ({})", "elige la región": "выберите регион",
    "cada {} turnos": "каждые {} ходов", "no cada {} turnos": "не каждые {} ходов",
    "{} ofrece la paz ({})": "{} предлагает мир ({})", "{} firma la paz ({})": "{} подписывает мир ({})",
    "{} ofrece la paz con {} ({})": "{} предлагает мир {} ({})", "{} firma la paz con {} ({})": "{} подписывает мир с {} ({})",
    "separada": "сепаратный", "de su alianza": "союзный",
    "separada, cede lo conquistado": "сепаратный, отдаёт захваченное", "de su alianza, cede lo conquistado": "союзный, отдаёт захваченное",
    "(si {}) {}": "(если {}) {}", "cantidad de {} {} {}": "количество {} {} {}",
    "elige un solo país en {}": "выберите только одну страну в {}",
    "pon el inicio una sola vez: «desde el turno» o la fecha o el turno del evento": "укажи начало только один раз: «с хода» или дату либо ход события",
    "esta ventana tiene «La suerte decide»: la IA siempre elige esa elección y su peso no se puede cambiar": "в этом окне есть «Решает случай»: ИИ всегда выбирает этот вариант, и его вес нельзя изменить",
    "«{}» es el reparto de «La suerte decide»: sin él se aplicarían todos los resultados a la vez": "«{}» — это распределение «Решает случай»: без него применились бы все исходы сразу",
    "esa condición elige qué guerra abre la ventana (quién la declara o a quién): sin ella se abriría con cualquier guerra": "это условие выбирает, какая война открывает окно (кто её объявляет или кому): без него окно открывалось бы при любой войне",
    # PHRASES
    'Quitar esa condición o acción': 'Удалить это условие или действие', 'Quitar esa condición': 'Удалить это условие',
    ' ataca las regiones de ': ' атакует регионы ', ' ataca a ': ' атакует ', ' (regiones de ': ' (регионы ',
    ' cuando ': ' когда ', ' esté en guerra con ': ' воюет с ', ', desde el ': ', с ', ' hasta el ': ' по ',
    ', después de la operación ': ', после операции ', ' (mientras tanto no busca otras guerras)': ' (тем временем не ищет других войн)',
    'Cuando ': 'Когда ', ' presiona a ': ' давит на ', ' para que se unan a su bando (': ', чтобы те присоединились к его стороне (', ' tratados cada ': ' договоров каждые ',
    ' turnos': ' ходов', ' % de declararles la guerra si no': ' % объявить им войну в противном случае',
    ' (desde el ': ' (с ', ' (turno ': ' (ход ', ' pone embargo a ': ' вводит эмбарго против ', ' declara la guerra a ': ' объявляет войну ',
    ' está en guerra con ': ' воюет с ', ' (desactivada)': ' (отключено)', ' o ': ' или ', ' y ': ' и ',
    AI_PICK: ' (ИИ выбирает этот вариант, %s %%)',
}


def _rx(shape):
    return re.compile('^' + re.escape(shape).replace(re.escape('{}'), '(.+?)') + '$', re.S)


# the most specific (more fixed text) first: «{} es {}» must not swallow «Si {} es invadido, …»
# (and those starting and ending with fixed text before those with a hole at one end: «{} propone … a {}» must not swallow ««…»: … (la IA elige esta, …)»)
_SHAPES = [(_rx(es), es, en) for es, en in sorted(SHAPES, key=lambda x: (x[0].startswith('{}') + x[0].endswith('{}'), -len(x[0].replace('{}', ''))))]
_LANG = [0.0, 'es']


def lang():
    """Editor language (idioma.json is written by the page's language selector); re-read if it changes."""
    f = os.path.join(gamepaths.ROOT, 'idioma.json')
    try:
        m = os.path.getmtime(f)
        if m != _LANG[0]:
            _LANG[0], _LANG[1] = m, json.load(open(f, encoding='utf-8')).get('lang', 'es')
    except (OSError, ValueError):
        pass
    return _LANG[1]


NOUNS = [('el país que recibe el evento', 'the country receiving the event'), ('un país liberable', 'a liberable country'),
         ('el país liberable', 'the liberable country')]
# sentences containing one of those names («… de un país liberable, …»): tried before replacing the names
_NOUN_SHAPES = [(_rx(es), es, en) for es, en in SHAPES if any(n in es for n, _x in NOUNS)]
_TABLES = {}
# level word of the event_lint war lines in the «Borrar N» notes ('aviso: <guerra>: <mensaje>'). Not a SHAPE: a generic
# 'aviso: {}' would also translate the prefix of every other 'aviso: …' note and stop the page matching its whole sentence
LINT_LEVELS = [('aviso: {}', 'warning: {}'), ('error: {}', 'error: {}')]


def _tables(lg):
    """SHAPES / NOUNS / PHRASES with their target in lg (English where the language has no entry)."""
    if lg not in _TABLES:
        tgt = {'ru': RU}.get(lg, {})
        import event_lint      # its war checks reach the notes of «Borrar N»; their text is only in the page's dictionary
        d = _client_dict(lg)
        _TABLES[lg] = {'client': [(es, d[es]) for es in (event_lint.M_WARALLY, event_lint.M_WARNOALLY, event_lint.M_WARLONE) if d.get(es)],'noun_shapes': [(rx, tgt.get(es, en)) for rx, es, en in _NOUN_SHAPES], 'shapes': [(rx, tgt.get(es, en)) for rx, es, en in _SHAPES],
                       'levels': [(es[:-2], tgt.get(es, en)[:-2]) for es, en in LINT_LEVELS],
                       'nouns': [(es, tgt.get(es, en)) for es, en in NOUNS], 'phrases': [(es, tgt.get(es, en)) for es, en in PHRASES],
                       'semi': [(rx, tgt.get(es, en)) for rx, es, en in _SHAPES if '; ' in es],
                       'ai_pick': tgt.get(AI_PICK, ' (the AI picks this one, %s %%)')}
    return _TABLES[lg]


def _en(s, depth=0, lg='en'):
    """Spanish server text -> lg (English by default)."""
    if not s or depth > 6:
        return s
    T = _tables(lg)
    hit = False
    for es, tr in T['client']:         # whole, before PHRASES turn their « y » / « o » into a mix of languages
        if es in s:
            s, hit = s.replace(es, tr), True
    sub = lambda g: _en(g, depth + 1, lg)
    if hit:
        for es, tr in T['levels']:
            if s.startswith(es):
                return tr + sub(s[len(es):])
    for rx, en in T['noun_shapes']:
        m = rx.match(s)
        if m:
            return en.format(*[sub(g) for g in m.groups()])
    for es, en in T['nouns']:            # before the sentences: «el país que recibe el evento posee Il de France» is not «{} recibe {} de {}»
        s = s.replace(es, en)
    for rx, en in T['semi']:             # a sentence with its own «; » (a warning), before the effect-list split cuts it in two
        m = rx.match(s)
        if m:
            return en.format(*[sub(g) for g in m.groups()])
    if '; ' in s and not s.startswith('«'):      # effect lists: each one separately
        return '; '.join(sub(x) for x in s.split('; '))
    m = re.match(r'^«(.*?)»: (.*?)( \(la IA elige esta, (\S+) %\))?$', s, re.S)      # «botón»: effects (and the one the AI picks)
    if m and '; ' in m.group(2):
        return '«%s»: %s%s' % (m.group(1), sub(m.group(2)), T['ai_pick'] % m.group(4) if m.group(3) else '')
    for rx, en in T['shapes']:
        m = rx.match(s)
        if m:
            return en.format(*[sub(g) for g in m.groups()])
    if '; ' in s:
        return '; '.join(sub(x) for x in s.split('; '))
    for es, en in T['phrases']:
        s = s.replace(es, en)
    return s


def L(x, force=None):
    """Translates the texts of a result (dict/list/str) into the editor language. The keys 'label', 'text' of the
    player texts (title, buttons), 'id' and similar are left alone."""
    lg = force or lang()
    if lg == 'es':
        return x
    # translated here with SHAPES (RU for ru, English where it lacks an entry); a whole text that only the page's
    # i18n_<lang>.json knows stays in Spanish for i18n.js
    return _walk(x, keep=_client_keep(lg), lg=lg)


_CLIENT = {}


def _client_keep(lg):
    """Whole texts editor/i18n_<lg>.json translates (exactly or as a phrase with {} slots) and the server's own whole
    sentences do not: left in Spanish for i18n.js, which no longer matches them once PHRASES or a generic shape have turned
    part of them («… si is not el que quieres»)."""
    if lg not in _CLIENT:
        own = set(RU) if lg == 'ru' else {es for es, _x in SHAPES}
        d = _client_dict(lg)
        keys = {k for k, v in d.items() if v and k not in own and '{}' not in k}
        fixed = lambda k: len(k.replace('{}', ''))
        specific = lambda k: fixed(k) >= 14      # as in L_msg: nothing generic like «{} es {}»
        shapes = [(max(k.split('{}'), key=len), _rx(k), fixed(k)) for k, v in d.items() if v and '{}' in k and k not in own and specific(k)]
        mine = [(rx, fixed(es)) for rx, es, _x in _SHAPES if es in own and specific(es)]
        best = lambda s, xs: max([n for rx, n in xs if rx.match(s)] or [0])
        # ru: 4.3 left every note to the page; one its phrases (3+ words) mostly cover also stays whole, since « y » / « o » /
        # «{} es {}» of the server would break them («cambian de dueño или controlador»)
        cover = _phrase_cover(d) if lg != 'en' else None

        def keep(s):
            if s in keys:
                return True
            mx = best(s, mine)
            if best(s, [(rx, n) for nd, rx, n in shapes if nd in s]) > mx:      # the more specific of the two wins
                return True
            return bool(cover) and not mx and cover(s) * 2 >= len(s.strip()) and not any(es in s for es, _x in _tables(lg)['client'])
        _CLIENT[lg] = keep
    return _CLIENT[lg]


def _phrase_cover(d):
    """Characters of s that the page's phrases (keys of three or more words, longest first, like i18n.js PHRASE_RE) cover."""
    idx = {}
    for k, v in d.items():
        if v and '{}' not in k and len(k.split()) >= 3:
            m = re.search(r'\w+', k)
            if m:
                idx.setdefault(m.group(0).lower(), []).append((m.start(), k))
    for xs in idx.values():
        xs.sort(key=lambda x: -len(x[1]))

    def cover(s):
        n, end = 0, 0
        for m in re.finditer(r'\w+', s):
            for o, k in idx.get(m.group(0).lower(), ()):
                st = m.start() - o
                if st < end or st < 0:
                    continue
                seg = s[st:st + len(k)]
                if (seg == k or seg[:1].lower() + seg[1:] == k) and not (k[0].isalnum() and st and s[st - 1].isalnum()) \
                        and not (k[-1].isalnum() and st + len(k) < len(s) and s[st + len(k)].isalnum()):
                    n, end = n + len(k), st + len(k)
                    break
        return n
    return cover


_CLIENT_DICT = {}


def _client_dict(lg):
    """editor/i18n_<lg>.json ({} if missing)."""
    if lg not in _CLIENT_DICT:
        try:
            _CLIENT_DICT[lg] = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'editor', 'i18n_%s.json' % lg), encoding='utf-8'))
        except (OSError, ValueError):
            _CLIENT_DICT[lg] = {}
    return _CLIENT_DICT[lg]


KEEP = {'label', 'id', 'file', 'type', 'name', 'country', 'a', 'b', 'targets', 'trig_a', 'trig_b', 'date', 'expires', 'region_list', 'sid',
        'units', 'nations', 'display', 'title', 'desc', 'ai', 'when', 'colors', 'dirty'}
KEEP_DEEP = {'title', 'desc', 'ai', 'when', 'colors', 'dirty', 'nations', 'units', 'targets', 'trig_a', 'trig_b'}   # player texts and data


def _walk(x, key=None, keep=None, lg='en'):
    if key in KEEP_DEEP:
        return x
    if isinstance(x, str):
        return x if key in KEEP or (keep and keep(x)) else _en(x, lg=lg)
    if isinstance(x, list):
        return [_walk(v, key, keep, lg) for v in x]
    if isinstance(x, dict):
        return {k: (v if k in KEEP and not isinstance(v, (dict, list)) else _walk(v, k, keep, lg)) for k, v in x.items()}
    return x


def L_msg(s):
    """Loose error or warning message: only known whole sentences (other modules have their own texts)."""
    lg = lang()
    if lg == 'es' or not s:
        return s
    if lg != 'en' and _client_keep(lg)(s):      # as in L(): what only the page's dictionary knows stays in Spanish
        return s
    for rx, en in _tables(lg)['shapes']:
        m = rx.match(s)
        if m and len(rx.pattern.replace('(.+?)', '').replace('\\', '')) >= 14:      # nothing generic like «{} es {}»
            return en.format(*[_en(g, lg=lg) for g in m.groups()])
    return s

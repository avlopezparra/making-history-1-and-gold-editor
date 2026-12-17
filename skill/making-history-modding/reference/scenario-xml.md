# Scenario XML (`Modern Europe\system\scenarios\<scenario>\`)
- `scenario.xml`: dates (dateStart, dateEnd, nScenarioDuration, nTurnDuration, nStartYear), list of sharedData files
  (`SharedDataFileRef`; a path starting `../../ScenarioDefaults/` points to the game's defaults), `strMapName` +
  `fileMapProperties` = regionpack (`strMapName` must be a folder in DisplayLibraries/Maps with `xml/map.xml`, and
  `fileMapProperties` = `/../Modern Europe/system/DisplayLibraries/Maps/<pack>/xml/properties.xml`), `strMapViewsName`
  (empty → no political map: use `UnifiedMapViews`), `strSpriteLibName` / `strSpriteMapName` (empty = the scenario's own
  `DisplayLibraries\`, see `models.md`).
- Files in the scenario folder override the game's at the same relative path: `ui\art\2D\...` icons, `ui\art\3D\...` models.
- `scenarioInfo.xml`: ScenarioInfo (name, description, playable countries).
- `game.xml`: `<object type="GO" fromFile=...>` for every country*.xml / player*.xml / treaties.xml / waterWorld.xml;
  WorldMarket with Flow (objAidFlows, objTradeFlows) and ResourceTrade. A country file not listed here is not loaded.
- `gamestate.xml`: `Player` (strName, colCountryColor, bNonPlayable, sidName...), Alliance/AllianceMember,
  War (attacker/defender countries and alliances). **One Player per name.**
- `treaties.xml`: Treaty / TreatyAgreement + MilAccessTerm (military access).
- `country<X>.xml`: MECountry (government, capital, eCountryType, bSurrendered, nTransportCredits, CultureSet) containing
  `Region` (strOwner, strController, terrain, culture, population, infrastructure, fortification, agriculture)
  (a Region with no `sidName` shows the string `SID.Game.Region.Name.<strName, each word capitalised, then letters/digits only>`,
  e.g. Gulf of St. Lawrence -> `GulfOfStLawrence`; before renaming its strName set that ID as `sidName`, as the editor's rename does)
  > `City` (vecPosition, strPortForRegion, strInitialWorkOrder, Factory nIPUs/nTechLevel) and `Producer` (resource, output);
  Army / AirForce / Fleet (strRegion, vecPosition, UnitSummary strName/nNumber).
  **Every Region block lives in its owner's country file** — changing owner = moving the block (with cities/producers).
- `player<X>.xml`: MEPlayerData — AI personality (nAggressiveNature...), `DipRelInitialValueList > DipRelInitialValue`
  (initial relations 0–1000; keep A→B = B→A), `ResearchProjectInitRef`, `BasicRegionLists` (`Historic` = coveted regions), MEAIData.
- `waterWorld.xml`: the sea regions (274 in World).
- ScenarioDefaults: sharedDataUnitTemplates.xml, sharedDataFactories.xml, sharedDataResearch.xml, sharedData.xml, sharedDataEvents.xml.

MH1 vs Gold: Gold's unit templates have `nLandDefenseHitPercent` and Gold-only units; a scenario for one game needs
`convert_scenario.py` to run in the other (`scenario-conversion.md`). Gold has built-in partisans (MH1 uses the
`sharedDataPartisans.xml` event, toggled by the editor's «Partisans» switch).

## Validity rules (break them → the game won't create the match). The editor's **Validate** checks all of them.
- `eCountryType` only `COUNTRYTYPE_PLAYABLE | _FEATURED | _NON_FEATURED` (MINOR/MAJOR are invalid).
- Every `sid*` of a Player (e.g. sidShortDescription) must exist in a stringTable, even with empty text.
- `DipRelInitialValue` only inside `DipRelInitialValueList`, never loose in MEPlayerData.
- `ResearchProjectInitRef RESEARCH_COMPLETED`: every prerequisite must be completed too or have `bCompletedByDefault=true`.
- No war with attacker = defender, between members of one alliance, duplicated, or with an unregistered country;
  no units with 0 strength; no duplicate country or unit-template names.
- The scenario's land + sea regions = exactly the regionpack's regions (after `RegionRename`).
- Event actions that act for a player carry `strPlayer` (`events.md`), or the turn locks in game.

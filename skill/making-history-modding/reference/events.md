# Events, decisions, AI — and what locks a turn
Defs: `system/game/actionDefs.xml` (+ the `Modern Europe` copy), `brainDefs.xml`, `goalDefs.xml`, `gameDefs.xml`.
Events live in ScenarioDefaults `sharedDataEvents.xml` or a sharedData file listed in `scenario.xml`; per-country
reactions (`TriggerCountry`) in `country*.xml`; AI goals and war plans in `player*.xml`.

## The event editor (scenario editor → **Events** tab)
- Each event is shown in plain words («Class», «Type», «What it does»); clicking one opens its sheet (conditions, effects,
  choices, the linked decision and trigger).
- **＋ New → Event**: war on a date, embargo, ally protection, a decision (window with choices) or news; effects and conditions
  can be added to an existing event or to one choice of its decision (`POST /api/scen/event_add`). War / embargo /
  lift-embargo effects have a **Who** field (default: the event's country). For an event sent to all or several countries,
  war, embargo, pact and access effects ask for the acting country.
- Since 4.2: country pickers start blank «(elige)» and the server refuses a blank target («elige el país»); a country
  can't act on itself (war, embargo, lift, pact, access, relations, annex, independence); units need an existing region
  (sea regions allowed, for fleets); a region can't change hands twice in one choice; numbers are checked
  («<campo> debe ser un número»). Choices 2-4 start as «Nada». The human default (`strDefaultChoicePlayer`) is the
  do-nothing choice (the AI default is unchanged). Labels are made unique (`_unique_label`). Errors show under «Añadir».
- Multi-select on the map → countries → war by date, embargo, aid…: same events. **New war…** in the bar = war on a date.
- **War / embargo reactions** tab: every `TriggerCountry` (who reacts to an attack on whom, war/embargo likelihood 0–100).
- Everything is in memory until **Save scenario**.

## Event with a popup (XML)
1. **ScriptedEventDef** (`strTypeLabel`): who (`PlayerGenNames strName=X` or `PlayerGenAll`), trigger `objTriggerEval`:
   `TriggerEvalRandomChance nPercentChance` (re-evaluated every turn), `TriggerEvalUntilTurn nTurn`,
   `TriggerEvalUntilAnsweredPlayerDecision strDecisionType` (fires until answered: use it for one-time effects).
   Conditions: `AccessorRuleSet` (all must hold) with accessors (`AccessorGetCountry`, `AccessorGetRegion`, `AccessorIsAtWar`,
   `AccessorIsAllied`, `AccessorGetCurrentDate/Turn`…) + `RuleDefExpression expRession` (`exists(...)`, `!x.bSurrendered`,
   `region.nOwnerID == country.nCountryID`, `dateGameDate GTE MM/DD/YYYY`, `sizeOf(wars) LTE 0`). Silent effects: `CustomEffectDefActions objEffects`.
2. **PlayerDecisionTrigPlayEvent**: `otPlayEventType` (PlayEventNewScriptedEvent, PlayEventConqueredRegion…) + condition
   `scratch.objScriptEvent.strTypeLabel == '<event>'` → `strTypeToTrigger` = the decision.
3. **PlayerDecisionDef** = the window: `ArgumentList "Display Data"` strTitle/strDesc (literal or `computeFrom=getString(SID…)`);
   choices `PlayerDecisionChoiceDefCustom strLabel` with strTitle/strDesc/strEffect and `objChoiceEffects`.
   `strDefaultChoice` + `nDefaultChoicePercent` = AI choice (the AI rolls rand()%100 against it: use 100);
   `strDefaultChoicePlayer` = human default. News = a single «OK» choice.

## strPlayer: the rule that keeps turns from locking
Every action the game executes on behalf of a player looks the player up by **`strPlayer`**. Without it (or with it empty)
the game logs «Couldn't find ID of player country», «Can't find player» or «unable to find player», the decision stays
unanswered and **the turn locks**. Since 4.1 the editor always writes it. Actions that need it (and their subclasses, e.g.
`ActProposeDeclareWar` is a treaty proposal):

| Action (base type) | strPlayer = |
|---|---|
| `ActProposeTreatyDef` (war declarations, peace, pacts, military access, alliances) | the proposing country (`strFromCountry`) |
| `ActSetTradeRelations` (embargo / lift embargo, NEUTRAL/FAVORED/SANCTIONED/EMBARGOED) | the country that embargoes |
| `ActChangeTreatyState`, `ActRunTreatyStateProcessor` (accept/reject treaties), `ActCancelSingleDefensePact` | the country acting |
| `ActJoinAllianceWar`, `ActRejectAllianceWar` (alliance war votes) | the voting member |
| `ActAlterProp`, `ActIncrementProperty` (property changes, e.g. political-party shares) | the player whose data changes |
| `ActBuildObject`, `ActUnitOrder`, `ActCancelBuildOrder`, `ActCreateProducerBO`, `ActSetForceSize` | the owner |
| `ActEvalHistGoalRef`, `ActToggleGoalRef`, `ActAddLogEntry` | the player |

Value: a country name (`value="Germany"`) or, for the player the event runs for,
`inheritFrom="{Object:Single:Player}scratch.objPlayer.strName"`.
**Validate** flags every such action without strPlayer as an error, with the button **Set strPlayer on all actions**
(«Poner strPlayer en todas las acciones»): it uses the action's `strFromCountry`, else the event's player, else the event's
only country (events with several countries and no `strFromCountry` stay flagged: set them by hand). API:
`POST /api/scen/fix_event_players {"name"}`, then save. Old scenarios (e.g. The Modern World Reloaded) need this once.

## Other things that lock a turn or break a game (all flagged by Validate / event_lint)
- A decision with **no choices** (the window cannot be closed), or whose AI default choice is not one of its choices.
  A human default (`strDefaultChoicePlayer`) that is not a choice is a warning.
- An event that **changes a property of an object** (rename a region, change its culture) with ActAlterProperty: the game
  rejects it inside an event. Remove the action.
- **Transferring regions before signing peace**: with a battle in the region the turn can lock. Make peace first.
- **Peace without checking the war still exists** (`AccessorIsAtWar`): a peace without war breaks the game.
- **War on a date with `TriggerEvalRandomChance`**: re-declared after every peace. Since 4.1 war-on-a-date is a one-time
  event; Validate reports old ones as errors (delete and recreate them). A repeating «Protection of an ally» that checks it is
  not already at war is only a warning.
- A war touching an **alliance member**: the whole alliance votes (human players must answer before ending the turn).
- **Create units** with an empty or unknown region; debug actions (`ActDevMakePeace`, «complete project»); `TriggerEvalRandomChance`
  with 0 % (still fires 1 % of turns); `PlayerGenAll` on a decision (every country gets the window).
- Starting wars: a country in an alliance whose war does not name that alliance is deleted by the game at load.
- A **choice uses a variable** (`{Object:…}scratch.x`) that only the event's conditions fill: the decision doesn't see it,
  «Failed to get GO with id -1», the choice is not executed and the turn doesn't end. Look it up in the decision too.
- **Cancel a defense pact** (`ActCancelSingleDefensePact`) without an `AccessorIsAllied` check: without a pact it fails.
- **Region handed back after a peace**: the peace already returns occupied regions, so a later transfer of the same region
  fails («… that already controls it») and the whole choice is rejected. Validate: error for a transfer to the country
  that signed an earlier `ActFormSeparatePeaceConcessions` in the same choice (M_PEACEBACK).
- **Check the owner of every region you transfer**: Validate checks region by region (`nOwnerID` / `nControllerID` /
  `strOwner` / `strController` of that region somewhere in the chain); it lists the unchecked ones (error for named regions,
  warning for the game-event region `scratch.objRegionEvent`).
- **Doubled braces** «{{» in a variable: the game rejects the whole file and the scenario doesn't load.
- A ScriptedEventDef sent to **all countries** while its window goes to one: it fires again every turn for every player.
  With `TriggerEvalUntilAnsweredPlayerDecision`, Validate compares the event's player generator with the trigger that opens
  the decision and reports a mismatch as an error (e.g. «PlayerGenAll ≠ PlayerGenNames United States»): use the same one.
- Validate also warns on malformed numbers («70%» in `nPercentChance` / `nDefaultChoicePercent`) and has a filter
  (Todos / Solo errores / Eventos), errors first.

## Testing events in the game (no GUI): `tools/event_ingame_test.py`
Runs the game's headless core (`bin/console.exe` in the game folder, via `mh_console.Console`); the GUI game and Steam are
not touched and nothing in the game folder is written. It hosts a single-player game, takes one nation, ends turns with the
CLI and answers every window of that nation the way the GUI does: notices (`ActToggleFeedbackRead`), event windows
(`ActGetPlayerDecision` then `ActSelectPlayerDecisionChoice`), treaty votes (`ActSelectDPChoice`).
```
python tools/event_ingame_test.py --game mh1|gold --scenario "<installed scenario>" --nation Germany --turns 5 --pick 1
    [--check "owner Bavaria = Germany"] [--check "war Italy Albania"] [--check "trade France Italy = Embargoed"]
    [--check "gov Hungary = Fascist"] [--check "resource Poland Oil >= 500"] [--check "relation A B >= 800"]
    [--check "research France EarlyTanks = RESEARCH_COMPLETED"] [--check "country Poland strCapital = Krakow"]
    [--check "units Masovia"] [--watch "controller Corsica"] [--cli "show wars {game} all"] [--out DIR] [--turn-limit 30]
```
- Exit code 0 ok, 1 freeze/crash/load failure, 2 a `--check` failed. Output: `report.json` (turn times, `fired` = every
  event window that came up for any nation, with turn and choice; `freeze` details; check results) and `console.log`
  (the game's full debug log with every action).
- How an LLM should use it: build the events in a test copy of a scenario installed under a new folder name (never an
  existing scenario), run once with `--pick 1` and once with `--pick 2` so both branches of every window run, put one
  `--check` per effect, then read `report.json`. A freeze reports its kind (`turn`, `decision`, `unresponsive`, `crash`,
  `load`), the open decisions and the last error lines. A turn flagged `ended_by_time_limit`, or a window in `defaulted`,
  means a window nobody could answer: in the GUI that turn would be frozen. Delete the test scenario afterwards.
- Choose a nation the events don't target with its own windows if you only want the AI's answers; use the targeted nation
  to test the human side. Load takes 7-13 s and a turn 6-13 s (MH1 and Gold, The Politics of Appeasement).

## Validate and the command-line checker
- Scenario editor **Validate** = scenario checks + `event_lint.issues` (events, AI blocks) + more (`editor.md`). Click an issue to
  open the object; fix buttons apply in memory, then **Save scenario**.
- From the source, without the editor:
  ```
  python tools/event_lint.py "<scenario name>" [--gold] [--prefix MOD_]
  ```
  `<scenario name>` = folder name in the game's scenarios (MH1, or Gold with `--gold`); `--prefix` limits it to events whose
  label starts with it. Prints `ERROR` / `WARNING` lines and `N errors, M warnings`; exit code 1 if there are errors. Read-only.

## Useful actions
| Action | Properties |
|---|---|
| ActProposeDeclareWar | strFromCountry, strToCountry, **strPlayer** |
| ActSetTradeRelations | strCountry, eTradeRelations, **strPlayer** |
| ActSetCountryGov | strCountry, strGovType |
| ActIncResourceStock | strCountry, strResource, nIncrement |
| ActGrantIndependence | strFromCountry, strToCountry |
| ActCountrySurrender | strLosingCountryName, strWinningCountryName |
| ActTransferRegionOwnership / Control | nRegionID, nNewCountryID |
| ActDevCreateUnits | strCountryName, strUnitTemplate, strRegionName (must exist), strUnitName, nNumUnits |
| ActIncDipRelations | nSourceCountryID, nTargetCountryID, nAmount |
| ActIncResearchProjectPoints | strCountry, strProjectName, nAmount (the editor's «Research Projects» effect; default 100) |
| ActSetNewCapital, ActSetRegionController, ActIncRegionPop, ActSetCountryAggressiveNature | — |

A starting embargo is most reliable as a turn-1 event. Liberation into a same-ideology state:
`GENERIC_<Gov>LiberateCountryDecision(_PlayEvent)` exist only for Democratic/Communist/Fascist; clone both for a new ideology.

## AI (player<X>.xml)
- `HistoricalGoalRef otGoalType=HGoalHelpCountryWinWar` + `HistoricalGoalTargetBlock` (CountryAName, CountryBName): if B attacks A,
  the owner helps A. Others: HGoalConquerCountry, HGoalAcquireRegions, HGoalOverpowerCountry, HGoalFormAlliance, HGoalAvoidWar,
  HGoalProtect/KeepRegions. A goal pointing to a parameter block or region list that does not exist is an error.
- `MEAIData > WarPlan > WarPlanOperation`: strTargetCountries / strTargetRegionList, dateTrigger, dateExpires, strPrereqOperations,
  **strWarTriggerCountriesA/B** (attack only when A and B are at war). `ForceAllegiancePlan` pressures target countries.

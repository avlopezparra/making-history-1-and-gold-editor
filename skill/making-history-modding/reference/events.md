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

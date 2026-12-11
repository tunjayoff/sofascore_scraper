# Data schema v1

This document defines the normalized data records returned by the HTTP API, the command line, and the exports, field by field: type, unit, whether a field can be null, where the value comes from in SofaScore's payload, and what it means.

`schema_version` is **1**. The schema's id is `sofascore.data/1`; the stream event envelope uses `sofascore.event/1`.

The field tables below are generated from the schema models, and the same models produce the JSON Schema printed by `ssc describe schemas`.

## 1. What the schema is, and what it is not

The application stores SofaScore's responses as received (one file per response). The normalized schema is a second, stable view of the same data:

- **Normalized records** have fixed field names, fixed types and fixed meanings that do not change when SofaScore renames or moves something. This document defines them.
- **Raw payloads** are SofaScore's responses, unchanged. They are returned on request (section 7). Nothing in this document constrains their content.

Records of version 1:

| Record | What it is | Given out by |
|---|---|---|
| [Sport](#sport) | a sport and its score family | `/sports`, `ssc describe sports` |
| [Category](#category) | a country, region or tour that groups tournaments | with tournaments |
| [Tournament](#tournament) | a competition (SofaScore's unique tournament) | `/tournaments` |
| [Season](#season) | one edition of a tournament | `/tournaments/{id}/seasons`, `/seasons/{id}` |
| [Participant](#participant) | a team, a single player or a pair | with events |
| [Event](#event) | a match: status, score, winner, quality | `/events`, export dataset `events` |
| [Slice](#slice) | one stored response about an event (statistics, lineups, …) and its state | `/events/{id}/slices`, export dataset `slices` |
| [Change](#change) | a change of an already stored event that a later read found | `/changes`, export dataset `changes` |
| [LiveEvent](#liveevent) | an event of a stream (live, change, job, system) | `ssc events`, `watch --stdout`, the sinks; no HTTP route |
| [Odds](#odds) | the odds of one market list of one event, from one provider, at one read | `/events/{id}/odds/{key}` |
| [OddsLine](#oddsline) | one outcome of one market at one read: the flat row of the odds export | export dataset `odds` |
| [StandingsRow](#standingsrow) | one team's row of a season's standings table | `/seasons/{id}/standings`, export dataset `standings` |

Not part of version 1:

- **Non-match data other than standings** (season information, cup trees, top players and teams, season odds, rankings, player statistics). These slices are stored and returned raw, like any slice.
- **Normalized content of slices.** A slice's payload (statistics, lineups, incidents, head-to-head, form, streaks, point-by-point) is SofaScore's response, unchanged. Version 1 normalizes the state of a slice, not its content.
- **Score families of unsupported sports.** An event of a sport without a score mapping is still a valid record: it carries the headline score and `score.family` is `null`.
- **Column names of tabular exports** (CSV, Parquet, SQLite). Tabular exports flatten each record's leaf fields using `_`-separated paths (such as `status_class`, `score_home`, `quality_observed_at_utc`).

## 2. Conventions

These hold for every record.

1. **Names** are lower snake case. A record is a JSON object.
2. **Every field is always present.** A field whose value is unknown or does not apply is `null`. It is never left out and never an empty string. A list is never `null`; it is empty.
3. **An object whose members would all be null is `null`** where the table says the field can be null (`stage`, `round`, `aggregate`, a side of `participants`, a score pair). `status`, `participants`, `score` and `quality` are always objects.
4. **Ids** are SofaScore's integers, unchanged. An id is only unique within its kind: an event id, a tournament id and a participant id can be the same number.
5. **Times** are strings in ISO 8601, in UTC, with the suffix `Z` and whole seconds: `2026-09-15T18:30:00Z`. Every such field ends in `_utc`. Two exceptions:
   - `change_ts` (and `old_change_ts`, `new_change_ts`) is SofaScore's own change time and is carried as the integer it is, in **epoch seconds**. It is a version stamp: compare it for equality or order.
   - `LiveEvent.ts` has milliseconds: `2026-10-01T12:00:00.123Z`.
6. **Durations** are in seconds.
7. **Sides.** `home` is the first-named side of SofaScore (`homeTeam`), `away` the second (`awayTeam`), in every sport, including individual sports such as tennis. A value of both sides is an object `{"home": …, "away": …}`.
8. **Enumerations** are lower snake case strings. Each is either closed or open:
   - **closed**: the listed values are all there is. A new value requires a new schema version. Closed are: `status.class`, `winner`, `aggregate.winner`, `quality.source`, `quality.settlement`, `Slice.state`, `Participant.type`, `CricketInnings.side`, and the `family` of each score structure.
   - **open**: new values can appear at any time without a new version; a consumer must tolerate a value it does not know. The tables mark them "open set". Open are: `status.type` (SofaScore's own), `Sport.score_family`, `PeriodsScore.format`, `SetsScore.format`, `Participant.gender`, `Slice.owner_kind`, `Slice.key`, `SliceError.reason`, `Odds.key`, `OddsLine.key`, `StandingsRow.table`, and `stream`, `type` and `source` of a `LiveEvent`.
9. **Text** is in English, as SofaScore gives it. Translations of names are not part of the schema.
10. **Scores** are integers. A value is taken from one SofaScore field and is not rounded or computed from others, except where its source says "derived".

## 3. Versioning

`schema_version` is one integer for the whole schema. It is 1.

Free, without a new version:

- adding a field to a record;
- adding a record type;
- adding a score family, with its own structure (a new value of `score.family`);
- adding a value to an open enumeration;
- a field that was always null (or a list that was always empty) starting to carry values.

A new version (2) is required for:

- removing or renaming a field;
- changing a field's type, unit or meaning;
- making a field that could not be null nullable;
- adding a value to a closed enumeration, or changing what a value means;
- changing which SofaScore field a normalized field is read from, when that changes its values.

Consequences for consumers: ignore fields you do not know; do not fail on an unknown value of an open enumeration; treat an event whose `score.family` you do not know by its headline score (`score.home`, `score.away`), which every family has.

Where the version is stated: the JSON Schema document carries it (`x-schema-version`), and `ssc describe schemas` and `ssc version` print it. A record does not carry `schema_version` itself; the container that delivers records does (API metadata, an export manifest). A stream event does not carry a version either: the id `sofascore.event/1` names the shape of its envelope, and a webhook body names its own shape (`sofascore.webhook/1`).

When version 2 exists, version 1 remains served alongside it for at least one release.

## 4. Entities

How the records refer to each other:

```
Sport ──< Category ──< Tournament ──< Season
                           │             │
                           └──────< Event >──────┐
                                     │  │        │
                     Participant >───┘  │        ├──< Slice
                     (home, away)       │        └──< Change
                                        └──< LiveEvent (by event_id)
```

An Event holds ids (`tournament_id`, `season_id`, `category_id`, the ids of its two sides) and, for the two sides, the name as well. The full Tournament, Season, Category and Participant records are fetched or exported separately and joined by id.

How to read the tables: "Source" is a path in SofaScore's event object, unless it says otherwise. The event object is what the `/event/{id}` response holds under `event`, and what a schedule page lists under `events`; both have the same fields. A path written for `homeTeam` or `homeScore` holds for `awayTeam` and `awayScore` in the same way. "Derived" means the application computes the value. "Null" says whether the field can be null. "Unit" is empty where a value has none.

### Sport

A sport. The 21 supported sports come from the sport registry, listed by `ssc describe sports` and `GET /api/v1/sports`.

<!-- fields:Sport -->
| Field | Type | Null | Unit | Source | Meaning |
|---|---|---|---|---|---|
| `slug` | string | no |  | `tournament.category.sport.slug` | SofaScore's slug of the sport, lower case. The key of a sport everywhere in the schema. |
| `name` | string | yes |  | `tournament.category.sport.name` | English name of the sport. |
| `id` | integer | yes |  | `tournament.category.sport.id` | SofaScore's numeric id of the sport; null when no stored payload has shown it. |
| `score_family` | string, open set: `football`, `periods`, `sets`, `innings`, `cricket`, `fight` | yes |  | sport registry (`sofascore_scraper/sports.py`) | Which score structure events of this sport carry (see Score). Null for a sport the platform has no score mapping for. |
<!-- /fields:Sport -->

```json example:Sport
{"slug": "football", "name": "Football", "id": 1, "score_family": "football"}
```

The items of `GET /api/v1/sports` are the registry's view of a sport, not this record: besides `slug`, `name` and `score_family` they carry `i18n_key`, the slices and `individual` (true for sports whose competitors are players rather than clubs: tennis, badminton, table tennis, padel, snooker, darts and MMA).

### Category

A country or region, or a tour such as ATP, that groups tournaments. In football and basketball a category is usually a country and has a `country_code`; in tennis it is a tour (ATP, WTA, Challenger, ITF) and has none.

<!-- fields:Category -->
| Field | Type | Null | Unit | Source | Meaning |
|---|---|---|---|---|---|
| `id` | integer | no |  | `tournament.category.id` | SofaScore's category id. |
| `sport` | string | yes |  | `tournament.category.sport.slug` | Slug of the sport the category belongs to. |
| `name` | string | yes |  | `tournament.category.name` | Name of the category, in English. |
| `slug` | string | yes |  | `tournament.category.slug` | SofaScore's slug of the category. |
| `country_code` | string | yes |  | `tournament.category.alpha2` | SofaScore's two-letter code of the category's country, as given (mostly ISO 3166-1 alpha-2; SofaScore uses `EN` for England). Null for a category that is not a country, such as ATP. |
<!-- /fields:Category -->

```json example:Category
{"id": 1, "sport": "football", "name": "England", "slug": "england", "country_code": "EN"}
```

### Tournament

A competition. This is SofaScore's *unique tournament* (Premier League, Wimbledon Men), the competition a user follows. SofaScore also has a non-unique "tournament" object for a part of a competition (a group, a qualifying draw); the schema calls that a [Stage](#stage) and includes it with the event.

<!-- fields:Tournament -->
| Field | Type | Null | Unit | Source | Meaning |
|---|---|---|---|---|---|
| `id` | integer | no |  | `tournament.uniqueTournament.id` | SofaScore's unique-tournament id. |
| `sport` | string | yes |  | `tournament.uniqueTournament.category.sport.slug`, else `tournament.category.sport.slug` | Slug of the sport. |
| `category_id` | integer | yes |  | `tournament.uniqueTournament.category.id`, else `tournament.category.id` | Id of the tournament's Category. |
| `name` | string | yes |  | `tournament.uniqueTournament.name` | Name of the tournament, in English. |
| `slug` | string | yes |  | `tournament.uniqueTournament.slug` | SofaScore's slug of the tournament. |
<!-- /fields:Tournament -->

```json example:Tournament
{"id": 21, "sport": "football", "category_id": 1, "name": "EFL Cup", "slug": "efl-cup"}
```

### Season

One edition of a tournament.

<!-- fields:Season -->
| Field | Type | Null | Unit | Source | Meaning |
|---|---|---|---|---|---|
| `id` | integer | no |  | `season.id`; `seasons[].id` of the season list | SofaScore's season id. |
| `tournament_id` | integer | no |  | `tournament.uniqueTournament.id` of the event that names the season, or the tournament whose season list holds it | Id of the Tournament the season belongs to. |
| `name` | string | yes |  | `season.name`; `seasons[].name` | Name of the season, for example `Premier League 26/27`. |
| `year` | string | yes |  | `season.year`; `seasons[].year` | The season's year text as SofaScore writes it: `26/27`, `2025`. |
<!-- /fields:Season -->

```json example:Season
{"id": 96185, "tournament_id": 21, "name": "EFL Cup 26/27", "year": "26/27"}
```

### Participant

A competitor of an event. SofaScore uses one kind of object, `team`, for a club, a national team, a single player and a doubles pair; `type` says which it is.

<!-- fields:Participant -->
| Field | Type | Null | Unit | Source | Meaning |
|---|---|---|---|---|---|
| `id` | integer | no |  | `homeTeam.id`, `awayTeam.id` | SofaScore's id of the competitor (the id space of `homeTeam` / `awayTeam`: teams, single players and pairs share it; it is not the person id of a squad player). |
| `sport` | string | yes |  | `homeTeam.sport.slug`, else the sport of the event | Slug of the sport. |
| `type` | string, one of `team`, `player`, `pair`, `other` | yes |  | `homeTeam.type`: 0 is `team`, 1 is `player`, 2 is `pair` | What the competitor is: `team`, `player` (one person, as in tennis singles), `pair` (two persons, as in tennis doubles) or `other` (a type code the platform does not know). Null when SofaScore gave no type. |
| `name` | string | yes |  | `homeTeam.name` | Name, in English. |
| `short_name` | string | yes |  | `homeTeam.shortName` | Short name. |
| `slug` | string | yes |  | `homeTeam.slug` | SofaScore's slug. |
| `name_code` | string | yes |  | `homeTeam.nameCode` | Three-letter code, for example `ARS`. |
| `country_code` | string | yes |  | `homeTeam.country.alpha2` | SofaScore's two-letter country code, as given. |
| `gender` | string, open set: `M`, `F` | yes |  | `homeTeam.gender` | Gender as SofaScore gives it. |
| `national` | boolean | yes |  | `homeTeam.national` | True for a national team. |
<!-- /fields:Participant -->

`type` mapping:

| SofaScore `type` | `type` | Typical use |
|---|---|---|
| 0 | `team` | clubs and national teams (football, basketball, baseball, cricket, e-sports, etc.) |
| 1 | `player` | single players (tennis singles, badminton, table tennis, snooker, darts, MMA) |
| 2 | `pair` | doubles pairs (tennis doubles, badminton doubles, padel); the raw payload names the two persons in `subTeams` |
| any other number | `other` | unknown type code |

The individual members of a pair (`subTeams`) and squad players are not part of version 1.

`GET /api/v1/teams/{team_id}` returns a stored competitor as this record plus `followed` (whether a team follow names it), read from the catalog and answered `not_found` until an event of the competitor is stored.

```json example:Participant
{"id": 54, "sport": "football", "type": "team", "name": "Peterborough United", "short_name": "Peterborough Utd",
 "slug": "peterborough-united", "name_code": "PET", "country_code": "EN", "gender": "M", "national": false}
```

### Event

A match. One record per SofaScore event id.

<!-- fields:Event -->
| Field | Type | Null | Unit | Source | Meaning |
|---|---|---|---|---|---|
| `id` | integer | no |  | `id` | SofaScore's event id. |
| `sport` | string | yes |  | `tournament.category.sport.slug` | Slug of the sport. Null when no stored payload says it. |
| `category_id` | integer | yes |  | `tournament.category.id` | Id of the Category. |
| `tournament_id` | integer | yes |  | `tournament.uniqueTournament.id` | Id of the Tournament. Null for an event without a unique tournament. |
| `season_id` | integer | yes |  | `season.id` | Id of the Season. |
| `stage` | [Stage](#stage) | yes |  | `tournament` | The part of the tournament. Null when neither id nor name is known. |
| `round` | [Round](#round) | yes |  | `roundInfo` | The round. Null when the event has no round information. |
| `start_utc` | string | yes | ISO 8601 UTC | `startTimestamp` | Scheduled start. For tennis this is the planned time, not the first point. |
| `status` | [Status](#status) | no |  | `status` | Status: SofaScore's triple and the platform's class. |
| `participants` | [EventParticipants](#eventparticipants) | no |  | `homeTeam`, `awayTeam` | The two sides. |
| `score` | [FootballScore](#footballscore) or [PeriodsScore](#periodsscore) or [SetsScore](#setsscore) or [InningsScore](#inningsscore) or [CricketScore](#cricketscore) or [FightScore](#fightscore) or [PlainScore](#plainscore) | no |  | `homeScore`, `awayScore` | The score, in the structure of the sport's score family. |
| `winner` | string, one of `home`, `away`, `draw` | yes |  | `winnerCode`: 1 is `home`, 2 is `away`, 3 is `draw` | Who won. Null while undecided and when SofaScore names no winner. |
| `aggregate` | [Aggregate](#aggregate) | yes |  | `homeScore.aggregated`, `awayScore.aggregated`, `aggregatedWinnerCode` | Aggregate of a two-legged tie. Null for every other event. |
| `slug` | string | yes |  | `slug` | SofaScore's slug of the event. |
| `custom_id` | string | yes |  | `customId` | SofaScore's short id of the pairing, used in its page addresses. |
| `quality` | [Quality](#quality) | no |  | derived | Provenance and reliability of the record. |
<!-- /fields:Event -->

```json example:Event
{"id": 16950622, "sport": "football", "category_id": 1, "tournament_id": 21, "season_id": 96185,
 "stage": {"id": 17, "name": "EFL Cup"},
 "round": {"number": 3, "name": "Round 3", "slug": "round-3"},
 "start_utc": "2026-09-15T18:30:00Z",
 "status": {"type": "finished", "code": 120, "description": "AP", "class": "completed"},
 "participants": {"home": {"id": 54, "name": "Peterborough United"}, "away": {"id": 23, "name": "Barnsley"}},
 "score": {"family": "football", "home": 3, "away": 3,
           "half_time": {"home": 2, "away": 2}, "regulation": {"home": 3, "away": 3},
           "after_extra_time": null, "penalties": {"home": 7, "away": 6}},
 "winner": "home", "aggregate": null, "slug": "peterborough-united-barnsley", "custom_id": "yseb",
 "quality": {"source": "event", "observed_at_utc": "2026-09-29T15:52:47Z", "change_ts": 1789504592,
             "settlement": "final", "provisional": false, "tier_hint": true, "stale": false,
             "status_regressed": false}}
```

The parts of an Event follow.

#### Status

<!-- fields:Status -->
| Field | Type | Null | Unit | Source | Meaning |
|---|---|---|---|---|---|
| `type` | string, open set: `notstarted`, `inprogress`, `finished`, `postponed`, `canceled`, `interrupted`, `suspended`, `willcontinue` | yes |  | `status.type` | SofaScore's status type. |
| `code` | integer | yes |  | `status.code` | SofaScore's status code, for example 100 (ended), 110 (after extra time), 120 (after penalties), 91 (walkover), 92 (retired). |
| `description` | string | yes |  | `status.description` | SofaScore's status text, in English, for example `Ended`, `2nd half`. |
| `class` | string, one of `not_started`, `live`, `completed`, `decided_without_play`, `void`, `unknown` | no |  | derived from `status.type`, then `status.code`, then `status.description` (`sofascore_scraper/status.py`) | The platform's class of the status. `not_started`: not begun. `live`: in progress, breaks included (half time, the night between two days of a cricket match: type `willcontinue`). `completed`: played and finished. `decided_without_play`: finished by walkover or retirement. `void`: postponed, cancelled, interrupted, suspended or abandoned. `unknown`: none of these; never silently treated as completed. |
<!-- /fields:Status -->

`class` is decided in this order: by `type`; for `type` `finished` by `code`; without a `type` by `code`; without both by `description`.

| `status.type` | `status.code` | `class` |
|---|---|---|
| `notstarted` | 0 | `not_started` |
| `inprogress` | any (e.g. 6–16, 20, 21, 28–31, 1001, 1002) | `live` |
| `willcontinue` | 141 (end of a day of a multi-day cricket match) | `live` |
| `finished` | 100 (ended), 110 (after extra time or overtime), 120 (after penalties) | `completed` |
| `finished` | 91 (walkover), 92 (retired) | `decided_without_play` |
| `finished` | any other code | `unknown` |
| `postponed`, `canceled`, `interrupted`, `suspended` | any (e.g. 60, 70, 80, 81, 90) | `void` |
| any other type | | `unknown` |

`void` means "there is no result to use now", not "this will never be played": a postponed or suspended match keeps its id and can move to `not_started` or `live` again. `decided_without_play` has a `winner` but its score is not the score of a played match; a retired tennis match keeps the games played until then.

Codes of in-progress matches differ by sport: football 6 (first half), 7 (second half), 31 (half-time); basketball 13 to 16 (quarters), 30 (pause); tennis 8 to 10 (sets); table tennis 11 and 12 (4th and 5th set); cricket 21 (1st inning) and `willcontinue` 141 (end of day); baseball 28 and 29 (8th and 9th inning); e-sports 1001 and 1002 (first and second game); 20 (started) when SofaScore has no period information; 30 (pause) in basketball, badminton and e-sports. They are given as received in `code` and `description`; the class is `live` for all of them. When `type` is absent, unknown codes map to `unknown`.

#### EventParticipants

<!-- fields:EventParticipants -->
| Field | Type | Null | Unit | Source | Meaning |
|---|---|---|---|---|---|
| `home` | [EventParticipant](#eventparticipant) | yes |  | `homeTeam` | The home side (the first-named side). Null when neither its id nor its name is known. |
| `away` | [EventParticipant](#eventparticipant) | yes |  | `awayTeam` | The away side (the second-named side). Null when neither its id nor its name is known. |
<!-- /fields:EventParticipants -->

#### EventParticipant

<!-- fields:EventParticipant -->
| Field | Type | Null | Unit | Source | Meaning |
|---|---|---|---|---|---|
| `id` | integer | yes |  | `homeTeam.id` / `awayTeam.id` | Id of the Participant. |
| `name` | string | yes |  | `homeTeam.name` / `awayTeam.name` | Name of the participant at the time the event was read. |
<!-- /fields:EventParticipant -->

#### Stage

<!-- fields:Stage -->
| Field | Type | Null | Unit | Source | Meaning |
|---|---|---|---|---|---|
| `id` | integer | yes |  | `tournament.id` | SofaScore's id of the stage. |
| `name` | string | yes |  | `tournament.name` | Name of the stage, for example `UEFA Champions League, Group A` or `Wimbledon, London, GB, Qualifying, 1st - 2nd Round`. |
<!-- /fields:Stage -->

A stage id is not a tournament id: in the Event example above the EFL Cup is tournament 21 and its stage is 17, while tournament 17 is the Premier League.

#### Round

<!-- fields:Round -->
| Field | Type | Null | Unit | Source | Meaning |
|---|---|---|---|---|---|
| `number` | integer | yes |  | `roundInfo.round` | Number of the round. |
| `name` | string | yes |  | `roundInfo.name` | Name of the round, for example `Quarterfinals`. League rounds have none. |
| `slug` | string | yes |  | `roundInfo.slug` | SofaScore's slug of the round. |
<!-- /fields:Round -->

A football or basketball league match typically has only `number`; a cup match and tennis matches have `number`, `name` and `slug` (for example 27, `Quarterfinals`, `quarterfinals`); some events (such as friendlies) have no round at all, and `round` is `null`.

#### Aggregate

<!-- fields:Aggregate -->
| Field | Type | Null | Unit | Source | Meaning |
|---|---|---|---|---|---|
| `home` | integer | yes |  | `homeScore.aggregated` | Aggregate score of this event's home side. |
| `away` | integer | yes |  | `awayScore.aggregated` | Aggregate score of this event's away side. |
| `winner` | string, one of `home`, `away`, `draw` | yes |  | `aggregatedWinnerCode`: 1 is `home`, 2 is `away`, 3 is `draw` | Who won the tie. |
<!-- /fields:Aggregate -->

`home` and `away` are the sides of this event, not of the first leg. Football and handball populate `aggregate`; no other sport reads `aggregated`.

#### Quality

<!-- fields:Quality -->
| Field | Type | Null | Unit | Source | Meaning |
|---|---|---|---|---|---|
| `source` | string, one of `event`, `listing` | no |  | which stored payload the record derives from | `event`: the record derives from the stored `/event/{id}` payload. `listing`: the event is known only from a schedule page (a fixture, or a match whose details were never fetched); slices do not exist. |
| `observed_at_utc` | string | yes | ISO 8601 UTC | time of the platform's request | When the platform read the `/event/{id}` payload the record derives from. Null for a `listing` record and for a record stored by a version that did not note the time. |
| `change_ts` | integer | yes | epoch seconds | `changes.changeTimestamp` | SofaScore's own time of its last change to the event. Carried as given; compare it for equality or order to detect a change. |
| `settlement` | string, one of `open`, `provisional`, `final` | no |  | derived: status class, `observed_at_utc`, `start_utc` and the refresh window setting | `open`: the event has not reached a terminal status, or has no `/event/{id}` payload. `provisional`: terminal status, but it was last read before start time plus the refresh window, so the result may still be corrected. `final`: it was read after the window closed (or the time of the read or the start time is unknown, or the refresh policy is off); the platform will not read it again by itself. |
| `provisional` | boolean | no |  | derived | True exactly when `settlement` is `provisional`. |
| `tier_hint` | boolean | yes |  | `tournament.uniqueTournament.hasEventPlayerStatistics`, `hasEventPlayerStatistics` | True when SofaScore offers player statistics for the event or its tournament, which marks the better covered competitions (their results are corrected sooner). False when both flags are false, null when neither is given. |
| `stale` | boolean | no |  | derived by comparing stored payloads | True when a schedule page read later than the event payload disagrees with it in status, winner, start time or a score field. The next refresh reads the event again. |
| `status_regressed` | boolean | no |  | derived from the change log | True when the event was stored as completed and a later read showed it as void. |
<!-- /fields:Quality -->

`settlement` rules. The refresh window is the setting `[refresh] window_hours` (default 72 hours); "gap" is `observed_at_utc` minus `start_utc`.

| `settlement` | Condition |
|---|---|
| `open` | the record is known only from a schedule page (`source` is `listing`), or its status class is `not_started`, `live` or `unknown` |
| `provisional` | otherwise, when the read time and the start time are known, the window is not 0, and the gap is smaller than the window |
| `final` | otherwise: the gap is at least the window; or the read time is unknown (a record stored without an observation time); or the start time is unknown; or the window is 0 (refresh policy off) |

A postponed match whose start moved into the future has a negative gap and stays `provisional` until it is read after the new start plus the window. `final` does not mean SofaScore will never change the event; it means the refresh policy will not read it again automatically.

### Score

The field `Event.score` has one of seven structures, chosen by the score family of the event's sport. The member `family` says which. Every structure begins with the same three fields:

| Field | Meaning in every family |
|---|---|
| `family` | `football`, `periods`, `sets`, `innings`, `cricket`, `fight`, or `null` for a sport without a score mapping |
| `home`, `away` | the headline score: what SofaScore displays as the result (`homeScore.display`, else `homeScore.current`) |

All score values are read from the two objects `homeScore` and `awayScore` of SofaScore's event; a source such as `period1` in the tables means `homeScore.period1` for the home value and `awayScore.period1` for the away value. A pair is `null` when SofaScore gave neither value.

| Sport | Family | Headline score is | What SofaScore's keys mean |
|---|---|---|---|
| football | `football` | goals including extra time, without the shoot-out | `period1` first half, `normaltime` 90 minutes, `display` the result shown, `current` includes shoot-out goals (not used), `penalties` the shoot-out, `aggregated` the tie |
| basketball | `periods` | points including overtime | `period1`–`period4` quarters, or `period2` and `period4` for a game of two halves; `normaltime` regulation; `overtime` overtime alone; `current` final |
| tennis | `sets` | sets won | `period1`–`period5` games per set (points in a match tie-break), `periodNTieBreak` tie-break points, `current` sets won |
| American football, Aussie rules | `periods` | points including overtime | `period1`–`period4` quarters, `normaltime`, `overtime`, `current` |
| ice hockey, floorball | `periods` | goals including overtime | `period1`–`period3` thirds, `normaltime`, `overtime`, `current` |
| handball, rugby, futsal, minifootball | `periods` | goals or points including overtime; in handball also the shoot-out goals | `period1`, `period2` halves, `normaltime`, `overtime`, `current`; handball also `penalties` and, in a second leg, `aggregated` |
| volleyball, badminton, table tennis | `sets` | sets won | `period1`–`period7` points per set, `current` sets won |
| padel | `sets` | sets won | as tennis: games per set, `periodNTieBreak`, a possible match tie-break |
| snooker | `sets` | frames won | `current` frames won; `period1` repeats `current` and is not a set |
| darts | `sets` | sets won, or legs won when the match is not played in sets | `periodN` legs won in set N when the event's `bestOfSets` is more than 1; otherwise (legs only, or a single set) `current` legs won |
| e-sports | `sets` | games won | `current` games won; `periodN` game N, either its own score (rounds, in finished CS2 series) or 1-0 for its winner; 0-0 for an unplayed game or the one being played |
| baseball | `innings` | runs including extra innings | `innings.inningN.run`, else `periodN`; `normaltime`, `overtime`; `inningsBaseball.hits`, `.errors` |
| cricket | `cricket` | runs of all innings | `innings.inningN` with `score`, `wickets`, `overs` per side |
| MMA | `fight` | none (SofaScore gives no score) | `winType`, `finalRound`; the winner in `winnerCode` |
| any other | none (`null`) | SofaScore's displayed score | not mapped |

#### ScorePair

<!-- fields:ScorePair -->
| Field | Type | Null | Unit | Source | Meaning |
|---|---|---|---|---|---|
| `home` | integer | yes |  | `homeScore.<key>` | Value of the home side. |
| `away` | integer | yes |  | `awayScore.<key>` | Value of the away side. |
<!-- /fields:ScorePair -->

#### FootballScore

<!-- fields:FootballScore -->
| Field | Type | Null | Unit | Source | Meaning |
|---|---|---|---|---|---|
| `family` | constant `football` | no |  | sport registry | Always `football`. |
| `home` | integer | yes | goals | `homeScore.display`, else `homeScore.current` | Headline score of the home side: goals including extra time, without the penalty shoot-out. |
| `away` | integer | yes | goals | `awayScore.display`, else `awayScore.current` | Headline score of the away side: goals including extra time, without the penalty shoot-out. |
| `half_time` | [ScorePair](#scorepair) | yes | goals | `period1` | Goals in the first half. |
| `regulation` | [ScorePair](#scorepair) | yes | goals | `normaltime` | Goals after 90 minutes. |
| `after_extra_time` | [ScorePair](#scorepair) | yes | goals | `display`, only when `status.code` is 110, or 120 when SofaScore sends `overtime`, `extra1` or `extra2` | Goals after extra time (cumulative, without the shoot-out). Null unless the match went to extra time. |
| `penalties` | [ScorePair](#scorepair) | yes | goals | `penalties` | Goals of the penalty shoot-out alone. |
<!-- /fields:FootballScore -->

How the stages relate, by status code:

| `status.code` | `regulation` | `after_extra_time` | `penalties` | `home` / `away` |
|---|---|---|---|---|
| 100 (ended) | final | null | null | equal to `regulation` (SofaScore's `display` and `normaltime` agree) |
| 110 (after extra time) | score after 90 minutes | final | null | equal to `after_extra_time` |
| 120 (after penalties), extra time played | score after 90 minutes | score after 120 minutes (level) | shoot-out | equal to `after_extra_time`; the winner is in `winner` |
| 120 (after penalties), straight to penalties | final, level | null | shoot-out | equal to `regulation`; the winner is in `winner` |

`after_extra_time` is populated only when extra time was played: always for status 110, and for status 120 only when SofaScore sends one of `overtime`, `extra1` or `extra2` (a match whose extra time ended 0–0 still sends them). A match that goes straight from 90 minutes to penalties has `after_extra_time` set to `null`.

Not mapped in version 1: the goals of each half of extra time (`extra1`, `extra2`) and of extra time alone (`overtime`).

#### PeriodsScore

<!-- fields:PeriodsScore -->
| Field | Type | Null | Unit | Source | Meaning |
|---|---|---|---|---|---|
| `family` | constant `periods` | no |  | sport registry | Always `periods`. |
| `home` | integer | yes | points | `homeScore.display`, else `homeScore.current` | Headline score of the home side: points including overtime; goals in the goal sports (ice hockey, handball, futsal, minifootball, floorball). |
| `away` | integer | yes | points | `awayScore.display`, else `awayScore.current` | Headline score of the away side: points including overtime; goals in the goal sports (ice hockey, handball, futsal, minifootball, floorball). |
| `format` | string, open set: `quarters`, `halves`, `thirds` | yes |  | sport registry (`sofascore_scraper/sports.py`); basketball: `quarters` when `period1` or `period3` is present, `halves` when only `period2` / `period4` are | How regulation time is divided: `quarters` (basketball, American football, Aussie rules), `halves` (basketball, handball, rugby, futsal, minifootball) or `thirds` (ice hockey, floorball). Null while no period score exists. |
| `periods` | array of [PeriodScore](#periodscore) | no |  | `period1` to `period4` | Points (goals in the goal sports) of each period of regulation time that has a score, in order. |
| `regulation` | [ScorePair](#scorepair) | yes | points | `normaltime` | Points (goals in the goal sports) at the end of regulation time. |
| `overtime` | [ScorePair](#scorepair) | yes | points | `overtime` | Points (goals in the goal sports) scored in overtime alone. Null without overtime. |
| `final` | [ScorePair](#scorepair) | yes | points | `current` | Final points (goals in the goal sports) including overtime. |
| `penalties` | [ScorePair](#scorepair) | yes | goals | `penalties` | Goals of the penalty shoot-out alone. Null without a shoot-out, and always null for basketball. In the one recorded handball shoot-out, `final` and the headline score include these goals. |
<!-- /fields:PeriodsScore -->

```json example:PeriodsScore
{"family": "periods", "home": 100, "away": 101, "format": "quarters",
 "periods": [{"number": 1, "home": 24, "away": 20}, {"number": 2, "home": 21, "away": 26},
             {"number": 3, "home": 25, "away": 22}, {"number": 4, "home": 22, "away": 24}],
 "regulation": {"home": 92, "away": 92}, "overtime": {"home": 8, "away": 9},
 "final": {"home": 100, "away": 101}, "penalties": null}
```

`PeriodsScore` is used for nine sports: basketball, American football, Aussie rules, ice hockey, handball, rugby, futsal, minifootball and floorball. In the goal sports (ice hockey, handball, futsal, minifootball, floorball) the values are goals; the schema unit stays `points` for compatibility within version 1.

In basketball, a game of two halves has its two scores in SofaScore's `period2` and `period4`; the schema numbers them 1 and 2 and sets `"format": "halves"`. For all other `periods` sports, `format` comes from the sport registry (`quarters` for American football and Aussie rules, `thirds` for ice hockey and floorball, `halves` for handball, rugby, futsal and minifootball) and `periods[].number` is `N` of SofaScore's `periodN`. Matches that send only `current`/`display` (or `normaltime` without period breakdown) have `format` `null` and an empty `periods` list. In handball shoot-outs, `current` and `display` include the shoot-out goals (unlike football).

#### PeriodScore

<!-- fields:PeriodScore -->
| Field | Type | Null | Unit | Source | Meaning |
|---|---|---|---|---|---|
| `number` | integer | no |  | `periodN`: N, except for basketball `halves`, where `period2` is 1 and `period4` is 2 | Position of the period within the format, starting at 1: quarter 1 to 4, half 1 to 2, or period 1 to 3. |
| `home` | integer | yes | points | `homeScore.periodN` | Points of the home side in the period (goals in the goal sports). |
| `away` | integer | yes | points | `awayScore.periodN` | Points of the away side in the period (goals in the goal sports). |
<!-- /fields:PeriodScore -->

#### SetsScore

<!-- fields:SetsScore -->
| Field | Type | Null | Unit | Source | Meaning |
|---|---|---|---|---|---|
| `family` | constant `sets` | no |  | sport registry | Always `sets`. |
| `home` | integer | yes | sets | `homeScore.display`, else `homeScore.current` | Headline score of the home side: sets won; the frames, legs or games won with the formats `frames`, `legs_won` and `games_won`. |
| `away` | integer | yes | sets | `awayScore.display`, else `awayScore.current` | Headline score of the away side: sets won; the frames, legs or games won with the formats `frames`, `legs_won` and `games_won`. |
| `format` | string, open set: `games`, `points`, `frames`, `legs`, `legs_won`, `games_won` | yes |  | sport registry (`sofascore_scraper/sports.py`); darts: `legs` when the event's `bestOfSets` is more than 1, else `legs_won` | What the score counts. `games`, `points`, `legs`: sets won, and each set counts games (tennis, padel), points (volleyball, badminton, table tennis) or legs (darts played in sets). `frames`, `legs_won`: no sets; `sets_won` and the headline score are the frames (snooker) or legs (darts played in legs only or in a single set) won. `games_won`: `sets_won` and the headline score are the games (maps) won in e-sports, and each set is a game. Null when the record has no score sheet. |
| `sets_won` | [ScorePair](#scorepair) | yes | sets | `current` | Sets won by each side; the frames, legs or games won with the formats `frames`, `legs_won` and `games_won`. |
| `sets` | array of [SetScore](#setscore) | no |  | `period1` to `period7` (tennis: to `period5`); tie-breaks from `period1TieBreak` to `period7TieBreak` (tennis: to `period5TieBreak`), in tennis and padel only | The sets that have a score, in order. Empty with the formats `frames` and `legs_won`. With `games_won` the games (maps) that have a score; a game SofaScore gives as 0-0 (not played, or the one being played while live) is left out. |
| `match_tiebreak` | boolean | no |  | derived from the set scores (`sofascore_scraper/status.py`) | True when the deciding set was a match tie-break (first to 10 points) and not a normal set. A heuristic: the last of three or five sets has a side with 10 or more. Always false outside tennis and padel. |
<!-- /fields:SetsScore -->

```json example:SetsScore
{"family": "sets", "home": 1, "away": 1, "format": "games", "sets_won": {"home": 1, "away": 1},
 "sets": [{"number": 1, "home": 6, "away": 7, "tiebreak": {"home": 6, "away": 8}},
          {"number": 2, "home": 6, "away": 2, "tiebreak": null},
          {"number": 3, "home": 1, "away": 0, "tiebreak": null}],
 "match_tiebreak": false}
```

The example above is a retired match (`status.code` 92, class `decided_without_play`, `winner` `home`). Retirement and walkover are carried in `status`, not in `score`. The current point of a live game (SofaScore's `point`) is not mapped.

`SetsScore` is used for eight sports: tennis, volleyball, badminton, table tennis, padel, snooker, darts and e-sports. Read `format` to see what the numbers count (darts changes its unit depending on whether the match is played in sets or legs):

| `format` | Sports | `home`, `away`, `sets_won` | `sets` |
|---|---|---|---|
| `games` | tennis, padel | sets won | games per set, with `tiebreak`; `match_tiebreak` can be true |
| `points` | volleyball, badminton, table tennis | sets won | points per set; no `tiebreak`, `match_tiebreak` always false |
| `legs` | darts played in sets (`bestOfSets` more than 1) | sets won | legs per set |
| `frames` | snooker | frames won | empty (`period1` only repeats `current`) |
| `legs_won` | darts in legs only or in a single set (`bestOfSets` 1, 0 or missing) | legs won | empty |
| `games_won` | e-sports | games won | the games (maps) from `periodN`, each as SofaScore sends it: the game's own score (rounds) or 1-0 for its winner; 0-0 games are left out; details are in the `esports_games` slice |

Up to `period7` is read for non-tennis set sports (tennis reads up to `period5`), and each set keeps its original number: a live payload carrying only `period4` produces a single set with `"number": 4`. In e-sports, finished round-based series (such as CS2) report the round score per map in `periodN`, while live payloads and titles without round scores report 1–0 for the map winner; unplayed maps reported as 0–0 are omitted.

#### SetScore

<!-- fields:SetScore -->
| Field | Type | Null | Unit | Source | Meaning |
|---|---|---|---|---|---|
| `number` | integer | no |  | `periodN` | Number of the set, starting at 1. |
| `home` | integer | yes | games | `homeScore.periodN` | What the home side won in the set, as `SetsScore.format` says: games in tennis and padel (points when the set is a match tie-break), points in volleyball, badminton and table tennis, legs in darts played in sets. In e-sports (`games_won`) the set is a game (map) and this is its score as SofaScore gives it: rounds in titles played in rounds (CS2), else 1 for the side that won the game and 0 for the other. |
| `away` | integer | yes | games | `awayScore.periodN` | What the away side won in the set, as `SetsScore.format` says: games in tennis and padel (points when the set is a match tie-break), points in volleyball, badminton and table tennis, legs in darts played in sets. In e-sports (`games_won`) the set is a game (map) and this is its score as SofaScore gives it: rounds in titles played in rounds (CS2), else 1 for the side that won the game and 0 for the other. |
| `tiebreak` | [ScorePair](#scorepair) | yes | points | `periodNTieBreak` | Points of the set's tie-break. Null when the set had none, and always null outside tennis and padel. |
<!-- /fields:SetScore -->

#### InningsScore

<!-- fields:InningsScore -->
| Field | Type | Null | Unit | Source | Meaning |
|---|---|---|---|---|---|
| `family` | constant `innings` | no |  | sport registry | Always `innings`. |
| `home` | integer | yes | runs | `homeScore.display`, else `homeScore.current` | Headline score of the home side: runs, extra innings included. |
| `away` | integer | yes | runs | `awayScore.display`, else `awayScore.current` | Headline score of the away side: runs, extra innings included. |
| `innings` | array of [InningScore](#inningscore) | no |  | `innings.inningN.run`, else `periodN` | Runs of each inning that has a score, in order. SofaScore gives the innings in `innings`; some leagues also give them as `period1` to `period9`, with the same values. An inning missing from `innings` is read from `periodN`. |
| `regulation` | [ScorePair](#scorepair) | yes | runs | `normaltime` | Runs after the scheduled innings. Null when SofaScore does not give it. |
| `extra_innings` | [ScorePair](#scorepair) | yes | runs | `overtime` | Runs scored in extra innings alone. Null without extra innings. |
| `hits` | [ScorePair](#scorepair) | yes | hits | `inningsBaseball.hits` | Hits of each side in the whole game. |
| `errors` | [ScorePair](#scorepair) | yes | errors | `inningsBaseball.errors` | Errors of each side in the whole game. |
<!-- /fields:InningsScore -->

#### InningScore

<!-- fields:InningScore -->
| Field | Type | Null | Unit | Source | Meaning |
|---|---|---|---|---|---|
| `number` | integer | no |  | `innings.inningN`, else `periodN`: N | Number of the inning, starting at 1; extra innings go on after 9. |
| `home` | integer | yes | runs | `homeScore.innings.inningN.run`, else `homeScore.periodN` | Runs of the home side in the inning. |
| `away` | integer | yes | runs | `awayScore.innings.inningN.run`, else `awayScore.periodN` | Runs of the away side in the inning. |
<!-- /fields:InningScore -->

#### CricketScore

<!-- fields:CricketScore -->
| Field | Type | Null | Unit | Source | Meaning |
|---|---|---|---|---|---|
| `family` | constant `cricket` | no |  | sport registry | Always `cricket`. |
| `home` | integer | yes | runs | `homeScore.display`, else `homeScore.current` | Headline score of the home side: runs of all its innings. |
| `away` | integer | yes | runs | `awayScore.display`, else `awayScore.current` | Headline score of the away side: runs of all its innings. |
| `innings` | array of [CricketInnings](#cricketinnings) | no |  | `homeScore.innings`, `awayScore.innings` | The innings of both sides, the home side's first, each side's in its own order. SofaScore numbers each side's innings separately and does not say which side batted first. |
<!-- /fields:CricketScore -->

#### CricketInnings

<!-- fields:CricketInnings -->
| Field | Type | Null | Unit | Source | Meaning |
|---|---|---|---|---|---|
| `side` | string, one of `home`, `away` | no |  | `homeScore.innings` or `awayScore.innings` | The side that batted. |
| `number` | integer | no |  | `inningN`: N | Number of the innings of this side, starting at 1. |
| `runs` | integer | yes | runs | `inningN.score` | Runs scored. |
| `wickets` | integer | yes | wickets | `inningN.wickets` | Wickets lost. |
| `overs` | number | yes | overs | `inningN.overs` | Overs bowled, in SofaScore's notation: the digit after the point counts balls, so 68.1 is 68 overs and one ball. |
<!-- /fields:CricketInnings -->

#### FightScore

<!-- fields:FightScore -->
| Field | Type | Null | Unit | Source | Meaning |
|---|---|---|---|---|---|
| `family` | constant `fight` | no |  | sport registry | Always `fight`. |
| `home` | integer | yes |  | `homeScore.display`, else `homeScore.current` | Headline score of the home side; SofaScore gives none for a fight, so null. |
| `away` | integer | yes |  | `awayScore.display`, else `awayScore.current` | Headline score of the away side; SofaScore gives none for a fight, so null. |
| `method` | string | yes |  | `winType` | How the fight was decided, as SofaScore abbreviates it, for example `UD` (unanimous decision), `SD` (split decision), `TKO`, `SUB` (submission); text, not an enumeration of the platform. Null while undecided. |
| `final_round` | integer | yes |  | `finalRound` | The round in which the fight ended. Null while undecided. |
<!-- /fields:FightScore -->

Notes on `innings` (baseball), `cricket`, and `fight` (MMA):
- Not mapped, and available only in the raw payload: cricket's `runRate` and `targetRunRate`, and MMA round durations (`time.period1` to `period5`).
- Cricket's `overs` uses overs.balls notation (e.g. `68.1` is 68 overs and 1 ball) and must not be summed as a decimal. The full scorecard is in the `innings` event slice (`/event/{id}/innings`).
- An MMA event has no numeric score, so it never emits `live.score_changed`.

#### PlainScore

<!-- fields:PlainScore -->
| Field | Type | Null | Unit | Source | Meaning |
|---|---|---|---|---|---|
| `family` | null | yes |  | sport registry | Always null: the sport has no score mapping. |
| `home` | integer | yes |  | `homeScore.display`, else `homeScore.current` | Headline score of the home side, as SofaScore displays it. |
| `away` | integer | yes |  | `awayScore.display`, else `awayScore.current` | Headline score of the away side, as SofaScore displays it. |
<!-- /fields:PlainScore -->

### Slice

One stored response of SofaScore about an event, or about another entity, together with its state. For an event the slices are the event payload itself (key `event`) and its detail endpoints.

<!-- fields:Slice -->
| Field | Type | Null | Unit | Source | Meaning |
|---|---|---|---|---|---|
| `owner_kind` | string, open set: `event`, `tournament`, `season`, `team`, `player`, `sport` | no |  | the request that fetched it | What the slice belongs to. |
| `owner_id` | integer | no |  | the request that fetched it | Id of the owner; for `event` the event id. |
| `key` | string, open set: `event`, `statistics`, `team_streaks`, `pregame_form`, `h2h`, `lineups`, `incidents`, `point_by_point`, `esports_games`, `innings`, `odds_featured`, `odds_all`, `odds_changes`, `winning_odds`, `seasons`, `schedule`, `standings`, `season_info`, `cuptrees`, `top_players`, `top_teams`, `season_odds`, `team_rankings`, `player_statistics`, `rankings` | no |  | slice registry (`sofascore_scraper/sports.py`) | Name of the slice, for example `event`, `statistics`, `lineups`, `incidents`. |
| `sub` | string | yes |  | slice registry | Sub-key for a slice that has several payloads per owner, for example the round of a schedule page. Null when the slice has one payload. |
| `state` | string, one of `ok`, `empty`, `error`, `not_requested` | no |  | the platform's bookkeeping | `ok`: a payload with data is stored. `empty`: SofaScore answered that it has no such data (404, or a response without content). `error`: the last attempt failed and it is unknown whether data exists. `not_requested`: the platform has not asked for it. |
| `has_payload` | boolean | no |  | the platform's bookkeeping | True when a payload is stored. A slice in state `error` can still hold the payload of an earlier successful read. |
| `fetched_at_utc` | string | yes | ISO 8601 UTC | time of the platform's request | When the stored payload was read. |
| `checked_at_utc` | string | yes | ISO 8601 UTC | time of the platform's request | When the slice was last asked for, whatever the outcome. |
| `error` | [SliceError](#sliceerror) | yes |  | the platform's bookkeeping | The last failure. Null unless the state is `error`. |
| `payload` | any JSON value | yes |  | the whole response | The stored SofaScore response, unchanged (see Raw on request). Present only when asked for; null otherwise. |
<!-- /fields:Slice -->

Core event slices (`ssc describe slices`):

| `key` | SofaScore endpoint | Sports |
|---|---|---|
| `event` | `/event/{id}` | all |
| `statistics` | `/event/{id}/statistics` | all (live and finished matches) |
| `team_streaks` | `/event/{id}/team-streaks` | all |
| `pregame_form` | `/event/{id}/pregame-form` | all |
| `h2h` | `/event/{id}/h2h` | all |
| `lineups` | `/event/{id}/lineups` | all but tennis, badminton, table tennis, floorball, darts, MMA, padel and snooker |
| `incidents` | `/event/{id}/incidents` | all but tennis, baseball, darts, e-sports, MMA, padel and snooker |
| `point_by_point` | `/event/{id}/point-by-point` | tennis, badminton, table tennis, darts (live and finished matches) |
| `esports_games` | `/event/{id}/esports-games` | e-sports (live and finished matches) |
| `innings` | `/event/{id}/innings` | cricket (live and finished matches) |

"All" includes unregistered sports. Slices marked "live and finished matches" are not requested before kick-off.

Opt-in slices (disabled unless selected, and never counted for completeness):
- **Event odds** (group `odds`, with the provider id as `sub`, controlled by `[client] odds_provider`, default `1`): `odds_featured` (`/event/{id}/odds/{provider}/featured`), `odds_all` (`/event/{id}/odds/{provider}/all`), `odds_changes` (`/event/{id}/odds/{provider}/changes`) and `winning_odds` (`/event/{id}/provider/{provider}/winning-odds`).
- **Other owners**:
  - `tournament`: `seasons` (the season list).
  - `season`: `schedule` (one payload per round or page, `sub` such as `round_12` or `last_0`), `standings` (`sub` `total` or `home`), `season_info`, `cuptrees`, `top_players`, `top_teams`, `season_odds` (provider `sub`).
  - `team`: `team_rankings`.
  - `player`: `player_statistics`.
  - `sport`: `rankings` (`sub` `5`, the ATP list).

`state` and `has_payload` together:

| `state` | `has_payload` | Meaning |
|---|---|---|
| `ok` | true | a payload with data is stored |
| `empty` | false | SofaScore has no such data for this owner (so far) |
| `error` | false | the last attempt failed; nothing is stored |
| `error` | true | the last attempt failed; the payload of an earlier read is still stored |
| `not_requested` | false | the application never asked |

```json example:Slice
{"owner_kind": "event", "owner_id": 16837335, "key": "statistics", "sub": null, "state": "ok",
 "has_payload": true, "fetched_at_utc": "2026-09-30T12:00:00Z", "checked_at_utc": "2026-09-30T12:00:00Z",
 "error": null, "payload": null}
```

#### SliceError

<!-- fields:SliceError -->
| Field | Type | Null | Unit | Source | Meaning |
|---|---|---|---|---|---|
| `reason` | string, open set: `403`, `429`, `5xx`, `timeout`, `network`, `parse`, `breaker`, `corrupt`, `other` | no |  | the platform's request | Why it failed. |
| `http_status` | integer | yes |  | the platform's request | HTTP status of the failed response, when there was one. |
| `at_utc` | string | yes | ISO 8601 UTC | time of the platform's request | When the attempt failed. |
| `count` | integer | no |  | the platform's bookkeeping | How many attempts in a row have failed. |
<!-- /fields:SliceError -->

### Change

A change of an already stored event that a later read found. SofaScore corrects results after the final whistle (a goal reassigned, a match abandoned later); its own `changes` object says which fields changed but not what they were. The application compares the stored payload with the new one and records old and new values.

<!-- fields:Change -->
| Field | Type | Null | Unit | Source | Meaning |
|---|---|---|---|---|---|
| `seq` | integer | no |  | the platform's change log | Sequence number of the change log. Increases by one per change; pass the last one seen to read the next changes. |
| `recorded_at_utc` | string | no | ISO 8601 UTC | time of the platform's request | When the platform found the change. |
| `event_id` | integer | no |  | `id` | Id of the Event. |
| `sport` | string | yes |  | `tournament.category.sport.slug` | Slug of the sport. |
| `tournament_id` | integer | yes |  | `tournament.uniqueTournament.id` | Id of the Tournament. |
| `start_utc` | string | yes | ISO 8601 UTC | `startTimestamp` | Scheduled start of the event after the change. |
| `seconds_after_start` | integer | yes | seconds | `changes.changeTimestamp` - `startTimestamp` | How long after the scheduled start SofaScore made the change: its change time, or the time the platform found the change when SofaScore gave none, minus the start. |
| `old_status_class` | string, one of `not_started`, `live`, `completed`, `decided_without_play`, `void`, `unknown` | yes |  | derived from `status` | Status class before. |
| `new_status_class` | string, one of `not_started`, `live`, `completed`, `decided_without_play`, `void`, `unknown` | yes |  | derived from `status` | Status class after. |
| `old_change_ts` | integer | yes | epoch seconds | `changes.changeTimestamp` of the stored payload | SofaScore's change time before. |
| `new_change_ts` | integer | yes | epoch seconds | `changes.changeTimestamp` of the new payload | SofaScore's change time after. |
| `status_regressed` | boolean | no |  | derived | True when the event went from completed to void. |
| `tier_hint` | boolean | yes |  | `tournament.uniqueTournament.hasEventPlayerStatistics`, `hasEventPlayerStatistics` | As `Event.quality.tier_hint`, at the time of the change. |
| `fields` | array of [ChangedField](#changedfield) | no |  | difference of the two payloads | The fields that changed, ordered by path. Compared are the status triple, the winner code, the start time and every score field. |
<!-- /fields:Change -->

```json example:Change
{"seq": 1, "recorded_at_utc": "2026-09-15T13:10:00Z", "event_id": 17099711, "sport": "football",
 "tournament_id": 17, "start_utc": "2026-09-15T04:00:00Z", "seconds_after_start": 32927,
 "old_status_class": "completed", "new_status_class": "completed",
 "old_change_ts": 1789474674, "new_change_ts": 1789477727, "status_regressed": false, "tier_hint": true,
 "fields": [{"path": "awayScore.current", "old": 0, "new": 1}, {"path": "awayScore.display", "old": 0, "new": 1},
            {"path": "awayScore.normaltime", "old": 0, "new": 1}, {"path": "awayScore.period1", "old": 0, "new": 1}]}
```

#### ChangedField

<!-- fields:ChangedField -->
| Field | Type | Null | Unit | Source | Meaning |
|---|---|---|---|---|---|
| `path` | string | no |  | the path itself | Path of the field in SofaScore's event object: `status.type`, `status.code`, `status.description`, `winnerCode`, `startTimestamp`, `homeScore.<key>`, `awayScore.<key>`. |
| `old` | any JSON value | yes |  | the stored payload | Value before, as SofaScore gave it. Null when the field did not exist. |
| `new` | any JSON value | yes |  | the new payload | Value after, as SofaScore gave it. Null when the field no longer exists. |
<!-- /fields:ChangedField -->

`path`, `old` and `new` are in SofaScore's terms, not in the terms of the normalized score, because a change records what SofaScore itself changed. The Event record of the same event shows the normalized state after the change.

### LiveEvent

An event of a stream. Producers append events to a durable log; `ssc events`, `watch --stdout` and the sinks (stdout, file, webhook) write them out in this shape, one JSON object per line. No HTTP route serves them. The envelope schema id is `sofascore.event/1`.

<!-- fields:LiveEvent -->
| Field | Type | Null | Unit | Source | Meaning |
|---|---|---|---|---|---|
| `stream` | string, open set: `live`, `change`, `job`, `system` | no |  | the producer | The stream the event belongs to. |
| `seq` | integer | no |  | the platform's stream log | Sequence number, one sequence for all streams of a data directory. Strictly increasing, not consecutive. De-duplicate on it. |
| `type` | string, open set: `live.status_changed`, `live.score_changed`, `live.stuck`, `change.recorded`, `job.started`, `job.finished`, `system.blocked`, `system.recovered`, `system.live_source_changed`, `system.sink_dropped` | no |  | the producer | Type of the event, prefixed with its stream. |
| `ts` | string | no | ISO 8601 UTC | the platform's clock | When the platform recorded the event, with milliseconds. |
| `event_id` | integer | yes |  | `id` | Id of the Event it is about. Null for events about no match. |
| `sport` | string | yes |  | the producer | Slug of the sport. |
| `tournament_id` | integer | yes |  | `tournament.uniqueTournament.id` | Id of the Tournament. |
| `source` | string, open set: `push`, `poll`, `job`, `system` | yes |  | the producer | How the platform learned of it. |
| `data` | object | no |  | the producer | Type-specific content (see LiveEvent data). |
<!-- /fields:LiveEvent -->

```json example:LiveEvent
{"stream": "live", "seq": 1842, "type": "live.status_changed", "ts": "2026-10-01T18:52:04.512Z",
 "event_id": 17124861, "sport": "football", "tournament_id": 17, "source": "poll",
 "data": {"from": "live", "to": "completed", "provisional": true, "change_ts": 1790880721}}
```

`seq` identifies an event for as long as the stream id of the data directory stays the same; the stream id changes only when the state database is recreated. Numbers are not consecutive within a stream, and after a connection gap the events of one match may skip intermediate states.

#### LiveEvent data

The content of `data` depends on `type`:

| `type` | `data` |
|---|---|
| `live.status_changed` | `from`, `to`: status classes. `change_ts`: SofaScore's `changes.changeTimestamp` of the event, an epoch integer, or null. `provisional`: true or false on the first `completed` of the event (true while start plus the refresh window has not passed), null on every other transition. `score`: the [Score](#score) structure for the observed event, null when it cannot be built |
| `live.score_changed` | `from`, `to`: each a [ScorePair](#scorepair)-like object `{home, away}` of the headline score. `change_ts` as above. `score`: the [Score](#score) structure |
| `live.stuck` | `status_class`: the class at the time (`live` or `not_started`). `start_utc`: ISO 8601 UTC of the start from which the sport's threshold is counted (the real play start for tennis), or null |
| `change.recorded` | `change_seq`: the `seq` of the [Change](#change) it announces |
| `job.started` | `job_id`, `kind`, `origin` (an object with `face`, `pid` and `host`) |
| `job.finished` | `job_id`, `kind`, `state`, `counts` (`details_done`, `details_total`, `failed_count`, `refreshed`, `refresh_changed`), `error_code` |
| `system.blocked` | `source`, `retry_in_s` (pause before the next try), `reason` (short refusal name such as `RateLimitError` or `APIError 403`) |
| `system.recovered` | `source`, `blocked_for_s` |
| `system.live_source_changed` | `sport`; `from`, `to`: the leading source before and after (`page`, `direct` or `poll`); `reason`: `push_connected`, `push_disconnected`, `push_silent` or `push_unavailable` |
| `system.sink_dropped` | `sink`, `reason` (`max_age` or `pruned`), `first_seq`, `last_seq`, `count` (null for `pruned`), and `max_age_seconds` for `max_age` |

A `live.status_changed` is emitted only when a previous class is known, so `from` is never null. A `live.score_changed` is emitted only while the event was live in the previous observation and stays live. It follows the headline score of [Score](#score): for the `sets` family that is the sets won (or the frames, legs or games won for formats without sets), so a game or point won inside a set does not emit `live.score_changed`, while the `score` field carries the per-set breakdown. A single-set darts match (`legs_won`) emits one `live.score_changed` per leg, while a darts match played in sets emits one per set won.

`source` names the source that produced the event: `poll`, `page` or `direct` for live observations, `job` for downloads and refreshes, and `system` for `system.*` events.

### Odds and standings

Odds are read from the event's odds slices (`odds_all`, `odds_featured`) and kept as a history of snapshots: a record is one read, and odds change until the event ends. API v1 serves them at `/events/{id}/odds/{key}` (oldest snapshot first; `?history=` for every snapshot) and the export dataset `odds` writes `OddsLine` rows. Standings come from the season slice `standings` at `/seasons/{id}/standings` and the export dataset `standings`.

`odds_featured` maps the values of SofaScore's `featured` object, each with its key as `label`; `odds_all` maps `markets`. Prices are kept as fractions as SofaScore gives them, with a decimal derived as `1 + fraction`, rounded to three places. `provider_name` is looked up from the built-in bookmaker table (`ODDS_PROVIDERS`, the same names as `GET /api/v1/odds/providers`) when the record is built, and is `null` for an unknown id. `winning_odds` and `season_odds` have no normalized model and are stored as raw slices.

#### Odds

One read of an odds slice of an event: a snapshot.

<!-- fields:Odds -->
| Field | Type | Null | Unit | Source | Meaning |
|---|---|---|---|---|---|
| `event_id` | integer | no |  | the request that fetched it | Id of the Event. |
| `key` | string, open set: `odds_all`, `odds_featured` | no |  | slice registry (`sofascore_scraper/sports.py`) | Odds slice the record comes from: `odds_all` or `odds_featured`. |
| `provider_id` | integer | yes |  | the request that fetched it | SofaScore's id of the bookmaker the odds come from. Which bookmakers SofaScore offers depends on the country it sees the request from; the platform stores no address or location of the machine. |
| `provider_name` | string | yes |  | derived from `provider_id` (`sofascore_scraper/sports.py`, `ODDS_PROVIDERS`) | Name of the bookmaker of `provider_id`, as SofaScore writes it (the same names as `GET /api/v1/odds/providers`); null when the platform's built-in list of bookmakers does not know the id. |
| `fetched_at_utc` | string | yes | ISO 8601 UTC | time of the platform's request | When the odds were read. A read is a snapshot: odds change until the event ends, and only a later read shows a later price. |
| `markets` | array of [OddsMarket](#oddsmarket) | no |  | `markets`, or the values of `featured` | The markets, in SofaScore's order. |
<!-- /fields:Odds -->

```json example:Odds
{"event_id": 17144927, "key": "odds_all", "provider_id": 1, "provider_name": "bet365",
 "fetched_at_utc": "2026-09-21T14:13:20Z",
 "markets": [{"market_id": 1, "name": "Full time", "group": "1X2", "period": "Full-time",
  "choice_group": null, "label": null, "is_live": true, "suspended": false,
  "choices": [{"name": "1", "fractional": "11/5", "decimal": 3.2, "initial_fractional": "13/10",
               "initial_decimal": 2.3, "change": 1, "winning": null},
              {"name": "X", "fractional": "8/13", "decimal": 1.615, "initial_fractional": "5/2",
               "initial_decimal": 3.5, "change": -1, "winning": null},
              {"name": "2", "fractional": "11/2", "decimal": 6.5, "initial_fractional": "31/20",
               "initial_decimal": 2.55, "change": 1, "winning": null}]}]}
```

#### OddsMarket

One market of a snapshot (match result, over/under, handicap, ...).

<!-- fields:OddsMarket -->
| Field | Type | Null | Unit | Source | Meaning |
|---|---|---|---|---|---|
| `market_id` | integer | yes |  | `marketId` | SofaScore's id of the market type (1 is the match result). |
| `name` | string | yes |  | `marketName` | Name of the market, for example `Full time`. |
| `group` | string | yes |  | `marketGroup` | Group of the market, for example `1X2` or `Home/Away`. |
| `period` | string | yes |  | `marketPeriod` | Part of the event the market covers, for example `Full-time`. |
| `choice_group` | string | yes |  | `choiceGroup` | Line of a market with several lines, for example `2.5` for over/under; null for a market with one line. |
| `label` | string | yes |  | key of `featured` | Name under which the featured odds list the market (`default`, `fullTime`, `asian`); null in the full list. |
| `is_live` | boolean | yes |  | `isLive` | True when the prices were offered during play. |
| `suspended` | boolean | yes |  | `suspended` | True when the market was closed for bets at the time of the read. |
| `choices` | array of [OddsChoice](#oddschoice) | no |  | `choices` | The outcomes of the market, in SofaScore's order. |
<!-- /fields:OddsMarket -->

#### OddsChoice

One outcome of a market and its price.

<!-- fields:OddsChoice -->
| Field | Type | Null | Unit | Source | Meaning |
|---|---|---|---|---|---|
| `name` | string | no |  | `choices[].name` | Name of the outcome as SofaScore gives it, for example `1`, `X`, `2`, `Over`. |
| `fractional` | string | yes |  | `choices[].fractionalValue` | Current price as a fraction, for example `11/5`. |
| `decimal` | number | yes |  | derived from `choices[].fractionalValue` | Current price as a decimal (1 + the fraction), rounded to three places. |
| `initial_fractional` | string | yes |  | `choices[].initialFractionalValue` | Opening price as a fraction. |
| `initial_decimal` | number | yes |  | derived from `choices[].initialFractionalValue` | Opening price as a decimal, rounded to three places. |
| `change` | integer | yes |  | `choices[].change` | Direction of the last change of the price: 1 up, -1 down, 0 none. |
| `winning` | boolean | yes |  | `choices[].winning` | True for the outcome that won once the event is settled; null while open or when SofaScore does not say. |
<!-- /fields:OddsChoice -->

#### OddsLine

The flat row of the `odds` export dataset: one outcome of one market of one snapshot.

<!-- fields:OddsLine -->
| Field | Type | Null | Unit | Source | Meaning |
|---|---|---|---|---|---|
| `event_id` | integer | no |  | the request that fetched it | Id of the Event. |
| `key` | string, open set: `odds_all`, `odds_featured` | no |  | slice registry (`sofascore_scraper/sports.py`) | Odds slice the row comes from. |
| `provider_id` | integer | yes |  | the request that fetched it | As `Odds.provider_id`. |
| `provider_name` | string | yes |  | derived from `provider_id` (`sofascore_scraper/sports.py`, `ODDS_PROVIDERS`) | As `Odds.provider_name`. |
| `fetched_at_utc` | string | yes | ISO 8601 UTC | time of the platform's request | When the snapshot was read. |
| `market_id` | integer | yes |  | `marketId` | As `OddsMarket.market_id`. |
| `market_name` | string | yes |  | `marketName` | As `OddsMarket.name`. |
| `market_group` | string | yes |  | `marketGroup` | As `OddsMarket.group`. |
| `market_period` | string | yes |  | `marketPeriod` | As `OddsMarket.period`. |
| `choice_group` | string | yes |  | `choiceGroup` | As `OddsMarket.choice_group`. |
| `label` | string | yes |  | key of `featured` | As `OddsMarket.label`. |
| `is_live` | boolean | yes |  | `isLive` | As `OddsMarket.is_live`. |
| `suspended` | boolean | yes |  | `suspended` | As `OddsMarket.suspended`. |
| `choice` | string | no |  | `choices[].name` | As `OddsChoice.name`. |
| `fractional` | string | yes |  | `choices[].fractionalValue` | As `OddsChoice.fractional`. |
| `decimal` | number | yes |  | derived from `choices[].fractionalValue` | As `OddsChoice.decimal`. |
| `initial_fractional` | string | yes |  | `choices[].initialFractionalValue` | As `OddsChoice.initial_fractional`. |
| `initial_decimal` | number | yes |  | derived from `choices[].initialFractionalValue` | As `OddsChoice.initial_decimal`. |
| `change` | integer | yes |  | `choices[].change` | As `OddsChoice.change`. |
| `winning` | boolean | yes |  | `choices[].winning` | As `OddsChoice.winning`. |
<!-- /fields:OddsLine -->

```json example:OddsLine
{"event_id": 17144927, "key": "odds_all", "provider_id": 1, "provider_name": "bet365",
 "fetched_at_utc": "2026-09-21T14:13:20Z", "market_id": 1, "market_name": "Full time", "market_group": "1X2", "market_period": "Full-time",
 "choice_group": null, "label": null, "is_live": true, "suspended": false, "choice": "1",
 "fractional": "11/5", "decimal": 3.2, "initial_fractional": "13/10", "initial_decimal": 2.3,
 "change": 1, "winning": null}
```

#### StandingsRow

One row of a season's table (`standings`, sub `total` or `home`); the row of the `standings` export dataset.

<!-- fields:StandingsRow -->
| Field | Type | Null | Unit | Source | Meaning |
|---|---|---|---|---|---|
| `tournament_id` | integer | no |  | the request that fetched it | Id of the Tournament. |
| `season_id` | integer | no |  | the request that fetched it | Id of the Season. |
| `table` | string, open set: `total`, `home` | no |  | the request that fetched it | Which table: `total` (all matches) or `home` (home matches only). |
| `group_name` | string | yes |  | `standings[].name` | Name of the table or group, for example `Premier League 26/27` or `Group A`. |
| `position` | integer | yes |  | `rows[].position` | Rank in the table, 1 for the first. |
| `participant_id` | integer | yes |  | `rows[].team.id` | Id of the Participant. |
| `participant_name` | string | yes |  | `rows[].team.name` | Name of the Participant. |
| `matches` | integer | yes |  | `rows[].matches` | Matches played. |
| `wins` | integer | yes |  | `rows[].wins` | Matches won. |
| `draws` | integer | yes |  | `rows[].draws` | Matches drawn; null in sports without draws. |
| `losses` | integer | yes |  | `rows[].losses` | Matches lost. |
| `scores_for` | integer | yes |  | `rows[].scoresFor` | Goals or points scored. |
| `scores_against` | integer | yes |  | `rows[].scoresAgainst` | Goals or points conceded. |
| `points` | number | yes |  | `rows[].points` | Table points (a fraction in a few sports). |
| `fetched_at_utc` | string | yes | ISO 8601 UTC | time of the platform's request | When the table was read. |
<!-- /fields:StandingsRow -->

```json example:StandingsRow
{"tournament_id": 17, "season_id": 96668, "table": "total", "group_name": "Premier League 26/27",
 "position": 1, "participant_id": 17, "participant_name": "Manchester City", "matches": 5,
 "wins": 5, "draws": 0, "losses": 0, "scores_for": 13, "scores_against": 5, "points": 15,
 "fetched_at_utc": "2026-09-21T14:13:20Z"}
```

## 5. What differs by sport

Everything not listed here is the same for every sport.

| | football | basketball | tennis |
|---|---|---|---|
| `score.family` | `football` | `periods` | `sets` |
| headline score | goals incl. extra time | points incl. overtime | sets won |
| `winner: "draw"` | possible | not seen | not possible |
| `aggregate` | two-legged cup ties | not mapped | never |
| `Participant.type` | `team` | `team` | `player`, or `pair` in doubles |
| `Category.country_code` | set for countries, null for international categories | as football | null (categories are tours) |
| `round` | league: number only; cup: number, name, slug | as football | number, name, slug |
| `start_utc` | kick-off | tip-off | the planned time on the order of play; the first point can be hours later |
| `decided_without_play` | not seen | walkover (code 91) | walkover (91), retired (92) |
| in-progress codes | 6, 7, 31 | 13–16, 30 | 8, 9, 10 |
| detail slices | the six common slices; `pregame_form` optional | as football | `statistics`, `team_streaks`, `h2h`, `point_by_point`; `pregame_form` optional; no `lineups`, `incidents` |

An optional slice is requested but does not count for completeness; a slice listed after "no" is not requested.

Other supported sports:

| Sport | `score.family`, format | Headline score | `Participant.type` | Extra or missing slices |
|---|---|---|---|---|
| American football, Aussie rules | `periods`, `quarters` | points incl. overtime | `team` | American football: `pregame_form` optional |
| ice hockey, floorball | `periods`, `thirds` | goals incl. overtime | `team` | ice hockey: `pregame_form` optional; floorball: no `lineups`; `statistics`, `pregame_form` optional |
| handball | `periods`, `halves` | goals incl. overtime and the shoot-out | `team` | |
| rugby | `periods`, `halves` | points incl. overtime | `team` | `statistics`, `lineups`, `incidents`, `pregame_form` optional |
| futsal, minifootball | `periods`, `halves` | goals incl. overtime | `team` | futsal: `statistics`, `lineups`, `incidents`, `pregame_form` optional; minifootball: `statistics`, `lineups`, `incidents`, `pregame_form` optional |
| volleyball, badminton, table tennis | `sets`, `points` | sets won | volleyball `team`; badminton `player` or `pair`; table tennis `player` | badminton, table tennis: `point_by_point`; no `lineups`; `pregame_form` optional; volleyball: `statistics`, `lineups`, `incidents`, `pregame_form` optional |
| padel | `sets`, `games` | sets won | `pair` | no `lineups`, `incidents`; `statistics`, `pregame_form` optional |
| snooker | `sets`, `frames` | frames won | `player` | no `lineups`, `incidents`; `statistics`, `pregame_form` optional |
| darts | `sets`, `legs` or `legs_won` | sets or legs won | `player` | `point_by_point`; no `lineups`, `incidents`; `pregame_form` optional |
| e-sports | `sets`, `games_won` | games won | `team` | `esports_games`; no `incidents`; `statistics`, `pregame_form` optional |
| baseball | `innings` | runs incl. extra innings | `team` | no `incidents`; `pregame_form` optional |
| cricket | `cricket` | runs of all innings | `team` | `innings`; `statistics`, `pregame_form` optional |
| MMA | `fight` | none | `player` | no `lineups`, `incidents`; `pregame_form` optional |

`statistics`, `point_by_point`, `esports_games` and `innings` are requested for live and finished matches only. Codes 91 and 92 give `decided_without_play` in every sport, and only football and handball fill `aggregate`.

## 6. JSON Schema

`ssc describe schemas` prints one JSON Schema document (draft 2020-12) with every record under `$defs`. How the rules of section 2 appear in it:

- every field is in `required`; a nullable field has `null` among its types;
- `additionalProperties` is not set, because fields may be added;
- a closed enumeration is an `enum`; an open one has no `enum` and lists its known values as `examples`;
- `Event.score` is a `oneOf` of the score structures, told apart by `family`;
- time fields have `"format": "date-time"`;
- `x-unit` and `x-source` carry the unit and the source column of the tables above.

The JSON Schema document describes version 1 as it is at a given release. It grows with every free change of section 3; a record that was valid stays valid.

## 7. Raw on request

"Raw" means the stored SofaScore payload: the parsed response serialized again, with the same values and key order as the response, though not byte for byte. The normalized records never replace it.

What a raw request returns:

- **For a slice** (`/events/{id}/slices/{key}/raw`, `?raw=1`, a Slice with its payload asked for, `ssc export --schema raw`): the stored payload of exactly that slice, and nothing else. No envelope, no `schema_version`, no renamed field, no added field.
- **For an event** (`/events/{id}/raw`): the payload of the slice `event`, that is SofaScore's event object (what SofaScore's `/event/{id}` response holds under its key `event`, without the outer wrapper).
- **Metadata travels beside the payload, not inside it.** Over HTTP: the `ETag` header (the payload's sha256) and `X-Sofascore-Fetched-At`. In a raw JSONL export: one line per slice, `{"event_id": …, "key": …, "sub": …, "fetched_at": …, "payload": …}`. In a Slice record: the field `payload` next to `fetched_at_utc`.
- **When no payload is stored** (state `empty`, `not_requested`, or `error` without an earlier payload), a raw request answers "not found" (error code `not_found`); it never invents an empty payload. A Slice record then has `"payload": null` and `"has_payload": false`.
- **Raw is not versioned.** Its content is whatever SofaScore sent on the day it was fetched. Two payloads of the same key fetched a year apart can differ in structure. `schema_version` says nothing about raw data.
- **Raw is the only place** for everything this schema does not map: translations, team colours, venue, referee, the live clock, the current tennis point, player details, and every slice's content.
- **Extra event fields for the web UI:** `GET /api/v1/events/{event_id}/extra` reads four unmapped values out of the stored event payload — SofaScore's result `note` (for example cricket's "India beat West Indies by 8 wickets"), the `series` score of a play-off series, the `venue` and the `referee`, each `null` when absent. It is an API v1 helper route (`EventExtra`), not a record of this schema, and `schema_version` does not cover it.

# Touchline — scouting and tactics lab

Touchline is a focused, read-only football analysis website with two working areas:

- **Manager Scout** retrieves current English Premier League player records from the official Fantasy Premier League public feed. It builds role-specific rankings, persistent shortlists, two-player comparisons, percentile profiles and source-grounded player dossiers.
- **Tactics Lab** combines formation, game model, mentality and build-up choices against an opponent setup. It produces an eight-axis diagnosis, phase plan, manager priorities, style stress test and game-state adaptations.

The product has no fixtures, scores, match centre, live-match polling or hidden API-key screen.

## Run

Python 3.9 or later is sufficient. There are no third-party runtime packages and no API key is required.

```bash
python3 -m football serve --host 127.0.0.1 --port 8000
```

Open <http://127.0.0.1:8000/>. The first scouting request uses the network; successful responses are cached for five minutes and an expired cache is clearly labeled stale if the provider becomes unavailable.

## Test

```bash
python3 -m unittest discover -s tests -v
```

Provider responses are mocked in the test suite, so tests do not depend on the network.

## Scouting method

The backend requests the keyless public endpoint `https://fantasy.premierleague.com/api/bootstrap-static/`. It retains provider totals and calculates per-90 values only when a player has recorded minutes. Missing values stay missing.

The UI has ten transparent tactical-role lenses:

| Unit | Role lenses |
|---|---|
| Goalkeeper | Shot stopper |
| Defence | Centre-back, full-back, wing-back |
| Midfield | Holding midfielder (6), central midfielder (8), attacking midfielder (10) |
| Attack | Winger/inside forward, all-round 9, creator 9 |

The profiles combine only available provider fields: expected goals and assists, goals, assists, threat, creativity, influence, defensive contribution, clearances/blocks/interceptions, recoveries, tackles, clean sheets, saves, bonus-system score and points. Each included metric is standardized across the role cohort, then combined with weights displayed in the UI. The resulting 5–95 score is a relative ordering aid, not an ability grade, transfer recommendation or forecast.

The detailed labels are analytical role lenses. The source labels players only as goalkeeper, defender, midfielder or forward, so Touchline never asserts that a defender is specifically a CB, LB or RB. Managers can use the role fit to shortlist candidates, then verify exact position, preferred foot, game model, contract and medical context separately.

Fantasy Premier League is the only active current player source. It covers the Premier League and has no verified equivalent Champions League player feed in this app. FPL definitions, availability information and totals can differ from independent scouting providers and can change when the provider corrects data.

## Tactics method

The sandbox supports 16 formations, including 4-3-3, 4-2-3-1, 4-1-4-1, 4-4-2 diamond, 4-2-2-2, 4-3-2-1, 3-4-3, 3-4-2-1, 3-5-2, 3-4-1-2, 3-1-4-2, 5-3-2 and 5-4-1. It offers 16 styles, three mentalities, five build-up structures, three tempos, three width settings, three defensive lines, three transition behaviors and five chance-creation instructions.

The output covers wide progression, central control, first-phase build-up, transition protection, box occupation, defensive compactness, counterpressing platform and overload escape. It then produces phase instructions, unit responsibilities, opposition instructions, a training-week focus and adaptations for protecting a lead or chasing the game.

In scouting, **minimum season minutes** is the playing-time threshold required to enter the cohort. The default 270 minutes is roughly three full matches and reduces unstable per-90 comparisons. **Provider availability** is FPL's current available/doubtful/injured/suspended/unavailable status and next-round probability; it is not an independent medical assessment. These definitions are also shown directly beside the filters.

These are inspectable coaching heuristics. The model does not use player quality, tracking data, fatigue, score state, set pieces or a learned match-outcome target, so the website never presents its output as a win prediction.

See [data notes](docs/LIVE_DATA.md), [methods](docs/METHODS.md) and [validation](docs/VALIDATION-v2.md).

## HTTP surface

| Route | Purpose |
|---|---|
| `GET /api/health` | Local process health |
| `GET /api/scout/players` | Normalized current Premier League player records and provenance |

Every other `/api/*` route returns 404. The static site and API bind to loopback by default.

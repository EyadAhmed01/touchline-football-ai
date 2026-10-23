# Touchline — scouting and tactics lab

Touchline is a focused, read-only football analysis website with two working areas:

- **Current Scout** retrieves current English Premier League player records from the official Fantasy Premier League public feed, then supports player filtering, transparent role-fit ranking and source-grounded player cards.
- **Tactics Lab** compares a chosen formation and approach against an opponent setup, scores five structural dimensions and suggests coaching responses from explicit rules.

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

The UI has three transparent profiles:

| Profile | Weights |
|---|---|
| Goal threat | xG/90 40%, goals/90 25%, threat/90 20%, points/90 15% |
| Creator | xA/90 40%, assists/90 25%, creativity/90 25%, expected goal involvements/90 10% |
| All-round attacker | expected goal involvements/90 35%, points/90 25%, influence/90 20%, threat/90 20% |

Each included metric is standardized across the currently filtered cohort, then combined with the displayed weights. The resulting 5–95 display score is a relative ordering aid, not an ability grade, transfer recommendation or performance forecast. The minimum-minutes filter defaults to 180 because per-90 values are unstable in very small samples.

Fantasy Premier League is the only active current player source. It covers the Premier League and has no verified equivalent Champions League player feed in this app. FPL definitions, availability information and totals can differ from independent scouting providers and can change when the provider corrects data.

## Tactics method

The sandbox supports 4-3-3, 4-2-3-1, 3-4-2-1, 4-4-2 and 3-5-2 with Balanced, Possession, Direct, Counter, High press and Low block approaches. Fixed formation/style attributes generate scores for wide progression, central control, press resistance, transition protection and box occupation. It also compares all approaches and explains the highest-scoring option.

These are inspectable coaching heuristics. The model does not use player quality, tracking data, fatigue, score state, set pieces or a learned match-outcome target, so the website never presents its output as a win prediction.

See [data notes](docs/LIVE_DATA.md), [methods](docs/METHODS.md) and [validation](docs/VALIDATION-v2.md).

## HTTP surface

| Route | Purpose |
|---|---|
| `GET /api/health` | Local process health |
| `GET /api/scout/players` | Normalized current Premier League player records and provenance |

Every other `/api/*` route returns 404. The static site and API bind to loopback by default.

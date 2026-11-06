# Touchline — football AI studio

Touchline is a manager-focused football intelligence product with three working areas:

- **Recruitment AI** fits live cohort models to current Premier League records. Its Vacancy Brief connects a manager-declared formation and style to one explicit role lens, then returns an evidence-grounded shortlist. The advanced Player Explorer provides player twins, an inspectable candidate index and source-grounded scout reports.
- **Manager Scout** retrieves current English Premier League player records from the official Fantasy Premier League public feed. It builds role-specific rankings, persistent shortlists, two-player comparisons, percentile profiles and source-grounded player dossiers.
- **Tactics Optimizer** produces an eight-axis diagnosis, phase plan and manager briefing, then searches 10,800 instruction combinations to surface strong, balanced plans and recommendation stability.

The product has no fixtures, scores, match centre, live-match polling or hidden API-key screen.

## Run

Use Python 3.9 or later. Current FPL data needs no API key.

```bash
python3 -m venv .venv
.venv/bin/pip install -e .
.venv/bin/python -m football serve --host 127.0.0.1 --port 8000
```

Open <http://127.0.0.1:8000/>. The first scouting request uses the network; successful responses are cached for five minutes and an expired cache is clearly labeled stale if the provider becomes unavailable.

## Test

```bash
.venv/bin/python -m unittest discover -s tests -v
```

Provider responses are mocked in the test suite, so tests do not depend on the network.

## Accounts and data

Production uses Google OpenID Connect and requires verified Google email identity. OAuth tokens are not stored. Random application sessions are hashed in the database, mutations require CSRF tokens, and secure cookies carry only opaque session and CSRF values.

The normalized schema stores users, OAuth identities, revocable sessions, saved player-role shortlists, tactical scenarios and audit events. SQLite is the zero-configuration local default; production requires PostgreSQL. See [security](docs/SECURITY.md) and [deployment](docs/DEPLOYMENT.md).

## Recruitment AI

The live AI service exposes five inspectable workflows:

1. **Vacancy Brief** ranks one declared role lens from one current provider snapshot. Formation and style are descriptive context; observed role metrics determine the ranking. Availability, evidence strength and FPL price remain separate.
2. **Player Twin** creates a role-weighted per-90 feature vector, robustly scales each dimension with the eligible cohort, and ranks neighbours by weighted distance.
3. **Candidate Ranker** combines role-fit percentile (58%), FPL-price-proxy percentile (14%), provider availability (12%) and evidence strength (16%) in the advanced explorer. The formula is visible and is not a transfer-success prediction.
4. **Scout Writer** produces only claims supported by an exact provider metric, per-90 value, percentile and cohort size. It does not call an LLM or add external biography, medical or video claims.
5. **Evidence Strength** combines playing-time sample size and feature completeness. It measures the evidence base, not the probability that a player will succeed.

Models fit at request time to the latest cached FPL cohort. Missing vector features are median-imputed and counted in evidence strength. The output supports discovery and review; it is not a future-performance or transfer-success prediction.

FPL price is a fantasy-game comparison proxy. Touchline does not treat it as a transfer fee, wage, valuation, affordability or attainability estimate.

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

These are inspectable coaching heuristics. The optimizer fixes formation, mentality and tempo, then evaluates every combination of 16 styles, five build-up structures, three widths, three defensive lines, three transition behaviors and five chance-creation choices. It does not use player quality, tracking data, fatigue, score state, set pieces or a learned match-outcome target, so the website never presents its output as a win prediction.

See [data notes](docs/LIVE_DATA.md), [methods](docs/METHODS.md) and [validation](docs/VALIDATION-v2.md).

## HTTP surface

| Route | Purpose |
|---|---|
| `GET /api/health` | Local process health |
| `GET /api/scout/players` | Normalized current Premier League player records and provenance |
| `GET /api/ai/model-card` | AI tasks, fitting method, validation status and excluded claims |
| `POST /api/ai/similarity` | Role-weighted nearest-neighbour player search |
| `POST /api/ai/transfers` | Constraint-aware multi-objective transfer ranking |
| `POST /api/ai/report` | Evidence-grounded automated scouting report |
| `POST /api/ai/brief` | Formation-aware single-vacancy shortlist with provenance and staff-verification gaps |
| `GET /api/auth/me` | Authentication status and signed-in manager profile |
| `POST /auth/logout` | Revoke the current session |
| `GET/POST/DELETE /api/shortlist` | Persistent user shortlist |
| `GET/POST /api/tactics/scenarios` | Persistent tactical plans |

Every other `/api/*` route returns 404. JSON requests are limited to 32 KiB. The static site and API bind to loopback by default.

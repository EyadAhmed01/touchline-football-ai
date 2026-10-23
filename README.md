# Touchline — Premier League & Champions League match centre

Touchline is a focused, read-only football match centre for two competitions:

- English Premier League
- UEFA Champions League

It shows every API-Football fixture returned for an available Cairo calendar date, including schedules, results, provider status, score, venue and round. The Free account provides a rolling Yesterday, Today and Tomorrow window, so the website exposes only those three choices. Only today is polled for live changes.

The website contains no table, transfer, player-ranking, scouting, model, synthetic-data or historical-research screens. Those features were removed from the web product because the available free current-season data could not support them consistently.

## Run

Python 3.9 or later is sufficient; the application has no third-party runtime dependencies.

```bash
cp .env.example .env
# Put the existing free API-Football key in .env on the server.
python3 -m football serve --host 127.0.0.1 --port 8000
```

Open <http://127.0.0.1:8000/>.

The key stays in `.env`, is sent only in the provider request header and is excluded from Git and release archives. There is no browser credential form.

## Test

```bash
python3 -m unittest discover -s tests -v
```

The deterministic suite mocks provider responses and does not consume the daily API quota.

## Data behavior

- The backend requests `fixtures?date=YYYY-MM-DD&timezone=Africa/Cairo` without the restricted current-season query parameters.
- Dates outside Yesterday, Today and Tomorrow are rejected locally before using provider quota.
- It then validates the exact Cairo kickoff date, selected competition ID and season, and removes duplicate fixture IDs.
- Historical provider snapshots are never presented as currently live.
- A valid zero-match response is shown as an empty date, not as an application error.
- Provider errors remain errors. The app does not substitute truncated sources, another competition, another season or synthetic matches.
- Live matches refresh every 90 seconds. Today without an in-play match refreshes every 15 minutes; other dates do not auto-refresh. Historical/future responses are cached for one hour. The local guard stops at 90 API-Football requests per UTC day, below the provider’s 100-request Free allowance.

See [current data notes](docs/LIVE_DATA.md) and [validation](docs/VALIDATION-v2.md).

## API research decision

The review used provider-owned documentation:

- [football-data.org coverage](https://www.football-data.org/coverage) includes Premier League and Champions League in its Free tier, but [free pricing](https://www.football-data.org/pricing) states that scores and schedules are delayed and registration supplies a separate token.
- [API-Football pricing](https://www.api-football.com/pricing) offers fixtures and livescores on Free with 100 requests/day, although available seasons are limited.
- [TheSportsDB documentation](https://www.thesportsdb.com/docs/api) says free methods are limited and livescores require Premium.
- [OpenLigaDB](https://www.openligadb.de/) is open and useful for community-maintained competitions, but it does not provide the verified Premier League coverage required here.

API-Football therefore remains the only active website source. football-data.org is a good future option for full tables and schedules after a separate free token is configured, but it is not silently mixed into the live score feed.

## Scope

The live website exposes only:

| Route | Purpose |
|---|---|
| `GET /api/live/options` | The two competitions, Cairo date and current season |
| `GET /api/live/status` | Safe connection and quota state; never the key |
| `GET /api/live/fixtures` | Exact-date Premier League or Champions League fixtures |
| `GET /api/health` | Local process health |

Legacy analytical Python modules and deterministic tests remain in the repository for reproducibility, but they are not linked or exposed as current-data website features.

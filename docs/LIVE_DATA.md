# Current match data

Verified 23 October 2026.

## Supported competitions

| UI name | Internal ID | API-Football league ID |
|---|---:|---:|
| Premier League | `england` | 39 |
| UEFA Champions League | `champions` | 2 |

The backend rejects every other competition and every non-World scope. The website has no region, league, season, provider or dataset switcher.

## Active provider

Touchline uses API-Football Free for exact-date fixtures. The configured account is verified as an active Free plan. The provider advertises all endpoints and competitions on Free, with 100 requests/day and limited season/date access. The active account currently accepts Yesterday, Today and Tomorrow. Touchline exposes only that rolling window and caps itself at 90 requests/day and 8/minute.

The full-season current-year endpoint is unavailable to this account, but the seasonless exact-date endpoint is permitted. Touchline requests the full date response and then validates:

1. league ID is exactly 39 or 2, matching the selected competition;
2. provider season matches the current selected season;
3. kickoff converted to Africa/Cairo equals the requested date;
4. fixture ID has not already appeared.

Today may display provider-confirmed live status. Yesterday and Tomorrow never display a live badge or run the 90-second poll. Any date outside the three-day window is rejected before an upstream call. Scores, clocks and statuses are never extrapolated.

## Alternatives reviewed

| Provider | Free coverage | Decision |
|---|---|---|
| football-data.org | Premier League and Champions League fixtures/results/tables; 10 calls/minute | Strong schedule/table fallback, but free scores and schedules are delayed and a separate registration token is required. Not mixed into the live feed. |
| TheSportsDB | Basic v1 access; 30 requests/minute | Rejected because free result sets are limited and livescores are a paid feature. |
| OpenLigaDB | Keyless, ODbL community data | Rejected for this UI because verified Premier League coverage was not available. |

Sources: [football-data.org coverage](https://www.football-data.org/coverage), [football-data.org pricing](https://www.football-data.org/pricing), [API-Football pricing](https://www.api-football.com/pricing), [TheSportsDB documentation](https://www.thesportsdb.com/docs/api), [OpenLigaDB](https://www.openligadb.de/).

## Limit boundary

No free provider guarantees unlimited real-time use. Touchline addresses this by keeping the feature set small, caching shared responses, polling only today while the match-centre page is active, and showing stale/error state instead of invented data. Tables, detailed match statistics, player profiles, transfers, scouting and ML screens are absent from the current website because their current-season free coverage was inconsistent.

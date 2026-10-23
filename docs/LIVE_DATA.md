# Current API data, World / Egypt — verified 18 October 2026

## Scope and what is actually free

Touchline has two explicit regions. **Egypt** is locked to Egyptian Premier League (API-Football ID 233; TheSportsDB ID 4829). It never loads the synthetic demo, World Cup data, Egypt Cup or the Egyptian national team into that workspace. Provider responses are filtered by league and season, even when the upstream endpoint returns unrelated records. World mode offers Bundesliga, English Premier League, La Liga, Serie A and Ligue 1.

| Provider | Account | Features implemented | Limits and verification |
|---|---|---|---|
| OpenLigaDB | None | Bundesliga current matchday, dated fixtures, table, goal timeline | Real keyless calls succeeded. Community data is ODbL; volunteer updates can lag. No explicit live-status field; kickoff-derived started state is labeled inferred. |
| TheSportsDB v1 | Shared documented free key `123` | Current league fixtures/results, selected dates, partial table; clubs derived from validated league records | Real Egyptian calls succeeded. Free returns were **one upcoming fixture, one recent fixture, five table rows**. It is not a complete schedule or guaranteed live-score feed. |
| API-Football Free | User's free account key | Live fixtures, score/clock/status, match stats, events, lineups, league tables, clubs, paginated player season stats, reported transfer history | The official free plan is 100 requests/day; app caps at 90 UTC-day requests. All endpoints are listed, but available seasons/coverage vary. Account-specific access is verified at runtime. |
| StatsBomb Open Data | None | Historical coordinate-event research and xG evaluation | Historical World research workspace only; it is not a current Egyptian event stream. |

Sources checked directly:

- [OpenLigaDB service / data license](https://www.openligadb.de/), [API examples](https://github.com/OpenLigaDB/OpenLigaDB-Samples).
- [TheSportsDB documentation](https://www.thesportsdb.com/docs/api), [pricing](https://api.thesportsdb.com/pricing): live scores are a premium feature. The free API is rate limited and responses are truncated.
- [API-Football pricing](https://www.api-football.com/pricing), [official endpoint guide](https://www.api-football.com/news/post/how-to-get-started-with-api-football-the-complete-beginners-guide), [terms](https://www.api-football.com/terms). The guide and pricing use different wording about season range; the app trusts the actual account response instead of assuming current-season access.

No paid subscriptions, trials requiring payment, purchases, or automatic upgrades are used. An API-Football key with an active **Free** plan is required; Pro/paid/unknown plans are rejected. Public access and a zero-cost tier do not make provider data unrestricted or MIT licensed. Observe the provider's terms for your intended use.

We tested alternative public feeds while researching: ESPN's Egyptian endpoints returned errors; FotMob API requests returned 404; Sofascore returned 403. They are not integrated. No authentication or access restrictions are bypassed, and the app does not scrape them.

## Verified current access with the connected Free account

The supplied key verified as an active **Free** plan. Actual calls established these distinct permissions:

- Full season queries for 2026 were rejected with the provider message: “Free plans do not have access to this season, try from 2022 to 2024.” The app remembers that restriction for 24 hours per key/season to avoid wasting calls.
- The documented `fixtures?live=all` endpoint returned current in-play matches successfully. The permitted seasonless `fixtures?date=YYYY-MM-DD` endpoint returned all four API-Football records for the Egyptian Premier League on the verified 20 October date. The backend de-duplicates and filters the full daily response to the exact Cairo date, selected league and season **before** returning it to the website. The Match centre defaults to Cairo today and provides Yesterday, Today and Tomorrow shortcuts. Only the current Cairo date is displayed or polled as live.
- Fixture-specific requests for an actual **2026 Egyptian Premier League match** succeeded: fixture metadata, team statistics and player appearances. The validated sample contained **40 player rows**, with 21 players meeting a 60-minute exposure threshold. This is one observed match, not a complete season or league.
- Provider-reported transfer history for a fixture-validated Egyptian club also succeeded. Unknown fees are preserved.

The app uses normal documented endpoints with the user's authorized Free key. It does not bypass authentication, season errors or other restrictions. Current live scores and fixture observations are a separate provider capability from full-season totals.

`Sync live & recent match players` uses provider fixture IDs from current live data or a validated same-season fixture listing, validates league and season against API-Football metadata, then stores player performance snapshots. Re-syncing a fixture replaces its previous snapshot. Multiple distinct fixture samples aggregate counts and minutes, preserving missing values and source IDs. A cohort uses either season records or observed-match records; it never combines both.

Where populated, Balanced ranking and similarity may also use the provider rating as an **unscaled rating measure**, not a per-90 count. Ratings are standardized within the selected cohort. Unknown goals/shots/tackles are not converted to zero; if defensive measures are absent, the Ball winner profile is unavailable. The UI lists the exact compared metrics. In the verified Egyptian match sample, only assists and ratings were populated for every eligible player, so the broader profile is limited to those two measures.

## Internal API configuration

The website has **no API-key page, form or credential-write endpoint**. All credentials belong to the backend. End users see football data and provenance, not API setup controls. Provider choice is automatic.

1. Get your own free account at [API-Football](https://dashboard.api-football.com/register), verify your email, then copy the key from the account dashboard. The provider states no credit card is needed for Free.
2. On the server, run `python3 -m football configure-api`. Enter the key at the hidden terminal prompt. The command verifies an active Free plan and writes a private `.env` file with owner-only permissions.
3. Alternatively set `APIFOOTBALL_KEY` in the server environment, or add it to the local `.env` using `.env.example` as a template.
4. Run `python3 -m football check-api` to verify the connection, then restart the server.
5. Open **Egypt → Match centre**. The backend automatically uses the permitted API-Football live feed alongside labeled free fixture/table coverage. In Recruitment lab, use **Sync live & recent match players** for current observations, or load full season pages only for years included by the account.

The secret is never embedded in frontend files, browser storage, provider URLs, Git or the release archive. The provider receives it only in an authorization header. The public server has no credential-writing route. `GET /api/live/status` returns safe operational metadata only.

If season totals are unavailable, the app reports that restriction while retaining separately permitted current live/fixture access. It never changes the selected year or substitutes synthetic data. No verified unrestricted, keyless, detailed Egyptian live-event/player feed was found among the tested providers.

## Freshness, quotas and failure behavior

- Fixtures poll only on the Match centre page while the document is visible: API-Football 90 seconds, OpenLigaDB 60 seconds, TheSportsDB 600 seconds. There is no background scheduled job.
- 90-second polling can use 40 provider calls/hour. A 100/day free plan cannot support continuous 24-hour high-frequency tracking plus full player ingestion. Cached requests are shared across browser clients; use watch mode during matches and load player data conservatively.
- Provider JSON is cached in `data/live-cache.sqlite3`. API requests and counters survive server restarts; the UTC daily limit and per-minute burst guard are enforced locally. The provider can also reject a request earlier if the same key is used elsewhere.
- Cache TTLs: API fixtures 90s, event/stat detail 120s, lineups 600s, tables 1h, teams/coverage 24h, player season pages and transfers 6h. Provider status is verified daily per key.
- If a refresh fails and a previous response exists, the old response is returned with **stale=true**, original retrieval time and the actual error. Missing-cache errors return explicit HTTP errors. Failed requests are held for 60 seconds to prevent retry storms.
- Retrieved time means when Touchline fetched the response, not when the provider last observed the game. Provider update timestamps are displayed separately when supplied. No clock or score is extrapolated.
- Invalid/foreign league records are discarded; partial tables and player cohorts are labeled. Unsupported measures remain null/absent, not zeros.

## Current-statistics ranking and reports

The current player model is distinct from the historical event model. Features are observed goals, assists, shots, key passes, tackles, interceptions and successful dribbles per 90. These are calculated only if both the provider count and positive exposure minutes exist. Missing key passes do not imply zero key passes.

The eligible cohort uses loaded league-season player-team rows, minimum minutes and an optional exact provider position. For each requested profile, only metrics present in **all eligible rows** are compared, and omitted metrics are listed. Population z-scores standardize features; zero-variance scales use one. Profiles:

- Creator: assists ×2, key passes ×3, dribbles ×1.
- Goal threat: goals ×3, shots ×2.
- Ball winner: tackles ×3, interceptions ×2.
- Balanced: all seven features ×1.

Balanced also includes populated provider ratings with weight 1, in their original rating units before z-scoring. Similarity compares the available Balanced metrics. Fit is the weighted mean z-score. Similarity is `1/(1+RMS standardized distance)`. Self and optionally a club are removed from the results. A player with multiple clubs has separate player-team rows; scouting lists the returned records separately instead of adding incompatible per-90 rates. Rankings are relative statistical baselines, not transfer-success probabilities or validated player valuations.

Player pages persist with their original retrieval timestamps. League-page completeness means all reported page numbers were fetched, not that the provider covers every professional player. The oldest fetch time is shown; use page refreshes to update previously loaded records. Rankings can span records fetched at different times. Experts and longitudinal outcomes are still required to evaluate recruitment relevance.

Scout narrative templates cite exact metric values, league, season, club, source URL and retrieval timestamp. Detailed match claims use only provider aggregate statistics. Coordinate pass networks, pressures, shot coordinates and off-ball shape are never manufactured from these aggregates. The original event-data xG model remains in the explicitly historical World workspace.

Transfer records are provider-reported completed-move history involving a club in the selected league. An external counterparty name may appear as historical context. `N/A`, `Loan` and unknown fee values remain unchanged; these records are not current market values or proof that a player is available.

## New API endpoints

Every live query takes `scope=world|egypt`, `league=germany|england|spain|italy|france|egypt`, optional `season=<start year>` and `provider=auto|openligadb|sportsdb|api-football`. Egypt mode permits only `league=egypt`; World excludes `egypt`.

| Endpoint | Extra parameters |
|---|---|
| `GET /api/live/options` | Region league lists, current season, Cairo date |
| `GET /api/live/status` | Safe connection/capability/usage state; never returns the key |
| `GET /api/live/scores` | Permitted in-play API, filtered by league/season |
| `GET /api/live/sync-matches` | `limit=1..3`; refresh validated real match-player snapshots |
| `GET /api/live/fixtures` | Optional `date=YYYY-MM-DD`; omitted date means today in Cairo |
| `GET /api/live/standings` | Provider table with group labels |
| `GET /api/live/teams` | Clubs from scoped provider records |
| `GET /api/live/coverage` | League-season provider capability flags |
| `GET /api/live/match` | `id`; validates league/season before requesting detail |
| `GET /api/live/players` | `page`, optional scoped `team`; persistent normalized snapshot |
| `GET /api/live/cohort` | Loaded player rows and page-completeness metadata |
| `GET /api/live/rank` | `profile`, optional `target`, `min_minutes`, `position`, `exclude_team` |
| `GET /api/live/report` | Loaded player `id` |
| `GET /api/live/transfers` | Scoped club `team` |

Responses expose source URL, retrieval time, stale flags and provider limitations where applicable. Provider errors use a readable message and code; they are not converted into empty “successful” datasets.

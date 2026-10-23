# World / Egypt extension — validation, 18 October 2026

## Implemented and verified

- Explicit World/Egypt mode controls. World supports five major European leagues; Egypt is restricted to Egyptian Premier League in API validation, provider normalization, player storage, ranking and reports.
- Three server-side providers: OpenLigaDB, TheSportsDB free v1, and API-Football active Free accounts only.
- Durable shared cache, retrieval timestamps, explicit stale-on-error responses, request coalescing, retry cooldown and a persistent 90-request UTC-day budget for API-Football.
- Live/refreshable fixture centre; optional date; tables; clubs; fixture score/status/statistics/timeline/lineups where available; transfer history; paginated season player snapshots; rankings/similarity and grounded reports.
- Server-only key configuration through a hidden terminal prompt/environment, owner-only .env persistence, and no browser credential page or credential-write API. The key is excluded from response data, URLs, browser storage, Git and release archives.
- Current season source data is kept separate from StatsBomb and synthetic data. API fields that are missing remain null or omitted.

## Real network probes

OpenLigaDB returned nine Bundesliga matchday fixtures and an 18-team table. TheSportsDB returned two Egyptian fixture-window records (one previous and one next), a five-row Egyptian table and seven clubs derived from the available scoped records. This is verified **partial free coverage**, not complete league coverage or a verified live-score feed. An unrelated-league response from the free all-teams endpoint was observed during research; that endpoint was deliberately not used for club discovery.

Browser checks verified World fixtures, Egypt-only competition selection, Egyptian table rows, detailed-data availability screens and server connection status. A seasonless calendar-day request returned all four API-Football Egyptian Premier League records for 20 October 2026; the website rendered four cards and did not present the historical cached statuses as currently live. The Cairo-today view for 23 October correctly rendered an explicit zero-match state. All displayed public API values came from provider responses, not manually entered statistics.

The user provided a key, which was verified as an active **Free** plan and stored only in private server configuration. Real calls confirmed that season-based 2026 access is restricted to 2022–2024, while the documented current live feed, current Egyptian fixture metadata/statistics/player records, and Egyptian club transfer history are permitted. The live feed returned 213 in-play records globally in one snapshot; filtering to the five supported World leagues returned a La Liga match, and filtering to Egyptian Premier League returned no in-play matches at that instant.

A completed real 2026 Egyptian fixture produced 40 player records; 21 met a 60-minute threshold. Browser QA during a live Egyptian Premier League fixture added a second 40-row snapshot, producing an 80-row, two-match partial cohort. The current-match cohort and reports identify their exact fixture samples. Only assists and provider ratings were populated across every 60-minute eligible player at verification time; unsupported comparison features remain unavailable. Duplicate snapshot refreshes, missing provider IDs and season/match separation have dedicated tests.

## Automated suite

Run `python3 -m unittest discover -s tests -v`. **48 tests passed locally** before release packaging. The expanded suite includes original historical/demo tests plus live provider, exact-date filtering/de-duplication, HTTP read-only configuration, cache concurrency, player-identity fallback and scope-isolation coverage. Deterministic tests require no external API and do not consume the user's quota. Tests never use synthetic records as application live data.

## Remaining external constraints

TheSportsDB Free does not offer guaranteed live scores. This key permits current live/fixture data but restricts full-season 2026 totals. League features can also vary. A 100/day quota cannot sustain 24-hour short-interval polling and bulk player ingestion. No verified free source here supplies a current Egyptian coordinate pass/pressure stream, comprehensive transfer valuations, off-ball tracking or independent recruitment relevance labels. The app makes these limits visible and does not claim 100% provider coverage.

# Current player data

Verified 23 October 2026.

Touchline uses the official Fantasy Premier League public `bootstrap-static` endpoint. It is keyless and supplies the current Premier League player list, clubs, broad positions, playing time, provider availability, Fantasy prices and current-season performance fields. The manager workspace uses attack, creativity, influence, defensive contribution, clearances/blocks/interceptions, recoveries, tackles, clean sheets, goals conceded, expected goals conceded, saves, bonus, discipline and set-piece-order fields when present. Fantasy prices are shown only as an FPL comparison proxy, never as transfer fees, wages, valuations or affordability.

The server normalizes numeric strings, preserves missing values and computes per-90 values as `total × 90 / minutes` only when minutes are greater than zero. It keeps the source URL and retrieval time in every response. Responses are cached for five minutes. When a refresh fails and an older cache exists, the response is marked stale and the website says it is cached; without a cache, the provider error is shown.

## Coverage boundary

The feed covers English Premier League players. It labels positions only as goalkeeper, defender, midfielder or forward; the more detailed CB, full-back, 6, 8, 10 and striker labels in Touchline are scoring lenses rather than asserted positions. It does not provide a comparable Champions League-wide player cohort, contracts, wages, transfer value, full injury history, tracking data, video, event locations or independently verified scouting grades. Availability news is provider-supplied and can change. Fantasy metrics have game-specific definitions and should be treated as one evidence source.

No fixture, score, live-match or result provider is called by the website.

## Free alternatives reviewed

- football-data.org offers free fixtures and tables, while detailed squad/player data is outside the free product needed here.
- API-Football Free returned current-season entitlement errors for player statistics on the configured account.
- TheSportsDB free access does not provide a complete current-season performance cohort suitable for these rankings.

The website therefore exposes one honest, consistent Premier League cohort instead of combining partial player sources or silently substituting old seasons.

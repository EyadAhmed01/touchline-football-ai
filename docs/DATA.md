# Data contract and acquisition limits

## Provenance

Provider: StatsBomb Open Data, https://github.com/hudl/open-data.
Pinned revision: `4b73468fc5b0f1950f9f66fada70ad3a4f9327cb`.

Each import downloads a competition-season match manifest, then event and lineup JSON for the earliest N matches by `(match_date, match_id)`. It retains exact source URL and byte SHA-256 for every file. There is no scraping of commercial football websites. The manifest is part of `data/real.json` and exposed via `/api/overview`. Acquisition is reproducible as long as the pinned upstream commit remains accessible; raw cache permits offline rebuilds.

The demo workspace is generated independently and has `kind=demo`, synthetic names and a fixed seed. Failed real-data requests never fall back automatically. The UI displays provenance on every screen, and exported reports include dataset kind. A new normalized real dataset atomically replaces the previous one; it never appends or mixes it with demo data.

## Schema

Dataset: schema version, kind, label, revision, notice, sources, matches.
Match: ID, date, home/away team, competition, source, player exposure rows, event rows.
Player exposure: provider player ID, name, team, first lineup position and minutes summed over lineup position intervals.
Event: provider UUID, match ID, type, minute, player/team, start/end coordinates, pass completion, shot outcome, provider xG, body part, possession ID, pass recipient and pressure indicator.

Provider positions are a coarse first-position label; changes during/across matches are not modeled. All team memberships in the selected sample are retained for team exclusions. Names are display fields; provider IDs drive joins.

Normalization rejects duplicate event UUIDs within a match and invalid start coordinates. Period 5 shootout events are excluded. Shots without locations are counted in aggregate metrics but excluded from training and shot maps. Missing xG remains null; sums include observed values only and the UI/report includes coverage. Missing completion outcome on a StatsBomb Pass means complete under provider semantics. Own goals are not shots and are not added to shot-goal counts; the UI deliberately does not present a match score inferred from shots.

## Licensing / attribution

The repository's original code and synthetic generator are MIT licensed. StatsBomb source data, its derived real-data artifacts and the official logo remain subject to the provider agreement. A copy of the pinned provider LICENSE.pdf is included for inspection; it controls over summaries here. The README asks for source attribution and the StatsBomb logo when sharing analyses. `public/statsbomb-logo.png` comes from the pinned repository's `img/SB - Icon Lockup - Colour positive.png`; it is used for attribution, not as project branding. Keep these notices when sharing real-data outputs. This project does not assert that public data is CC0 or give legal advice on downstream use.

## Coverage limits

Eight imported matches are a convenience sample, not comprehensive scouting coverage. Tournament selection, opponents, substitutions and team styles influence observed rates. No wages, market values, contracts, injury history, personality, training data, tracking or video are available. “Transfer recommendation” means an interpretable player-profile fit within this sample only. Increase data coverage and validate with expert review before drawing football conclusions.

# Product validation

Validated 23 October 2026.

## Automated checks

Run `python3 -m unittest discover -s tests -v` from the repository root. The suite verifies current-player normalization, per-90 arithmetic, missing-value handling, provider schema checks, shared caching, stale labeling, HTTP behavior and absence of match routes. Historical event-analysis utilities retain their arithmetic and data-quality tests but are not exposed by the website.

## Browser acceptance checks

- The sidebar contains only Current Scout and Tactics Lab.
- The scouting screen loads the current provider cohort and supports ten role lenses, club, availability, minutes, shortlist and search filters.
- Selecting two players produces a source-backed comparison; clicking a player opens a detailed percentile dossier.
- The tactical screen exposes 12 formations, 12 styles, three mentalities and five build-up structures.
- Changing any tactical control recalculates eight matchup axes, six phase instructions, manager priorities, in-game adaptations and style ordering.
- The site contains no match navigation, fixture cards, date selectors, score displays or live-match requests.
- Errors produce a readable empty state instead of synthetic data.

## Interpretation limits

Successful execution verifies calculations and product behavior. It does not establish that the scouting weights predict transfers or that the tactics model predicts match outcomes. Both surfaces state these limits where the result is shown.

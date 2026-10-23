# Match-centre validation

Validated 23 October 2026.

## Product surface

- The sidebar contains exactly Premier League and Champions League.
- The website contains no other league, Egypt/World partition, table, transfer, player, scouting, model, historical or synthetic-data controls.
- The live HTTP surface contains only options, safe connection status and exact-date fixtures.
- Fixture cards are read-only and expose only provider-supplied fields.

## Real provider probes

The configured API-Football Free connection returned:

- one Premier League match for 23 October 2026;
- four Premier League matches for 24 October 2026;
- an explicit zero-match Champions League result for 23 October 2026.

The backend used the seasonless exact-date route and filtered the global response to league, season and Cairo date. A historical response carrying an old in-play status did not receive a live badge.

## Browser checks

- Premier League loaded as the default competition and rendered the 23 October match.
- Champions League switched without stale Premier League cards.
- Yesterday, Today and Tomorrow use the same endpoint; there is no unrestricted calendar control.
- Dates outside the provider’s rolling three-day Free window are rejected locally before an API request.
- Historical/future selections disable live polling; Today restores it.
- Empty dates produce a clear no-matches panel.
- The browser console contained no warnings or errors during the verified default view.

## Automated checks

Run:

```bash
python3 -m unittest discover -s tests -v
```

The suite verifies exact-date filtering, competition isolation, duplicate removal, historical live-state suppression, quota/cache handling, credential secrecy, HTTP scope enforcement and absence of removed website controls. Provider calls are mocked.

## Remaining external constraint

API-Football Free allows 100 requests/day. The app’s 90-request guard and shared cache prevent accidental overuse, but continuous public multi-user live traffic requires a higher provider allowance or a separately configured source. This constraint is visible operationally and does not cause the app to fabricate or silently substitute records.

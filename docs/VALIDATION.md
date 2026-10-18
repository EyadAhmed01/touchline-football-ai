# Validation record — 18 October 2026

## Executed

- Python 3.14.8: `python3 -m unittest discover -s tests -v` — **15 tests passed**.
- Real ingestion: competition 43, season 106, earliest eight matches at pinned revision.
- Quality audit: **8 matches, 27,924 events, 156 shots, 244 player exposure records**. No missing shot xG, missing shot locations, or player events without lineup exposure. No audit errors. Small-sample warning retained.
- Demo and real xG training completed; artifacts saved separately.
- Local HTTP and UI smoke checks: match dashboard, dataset switch, real shortlist, reference-player similarity, candidate-to-report navigation, model evaluation table. Responsive layout visually inspected at the app browser's narrow viewport. Source banner and official StatsBomb attribution are visible in real mode.
- Offline fallback verified through synthetic API/test runs; startup has no network dependency.

## Measured real holdout

Training: six earliest selected matches, 111 located shots. Test: two selected matches, 45 shots and eight goals. Same-day matches use ID ordering. This is a smoke-size holdout, not a robust estimate of model quality.

| Model | Brier | Log loss | ROC AUC |
|---|---:|---:|---:|
| Logistic geometry baseline | 0.145781 | 0.462783 | 0.641892 |
| Constant training-prevalence baseline | 0.148201 | 0.476095 | 0.500000 |
| Provider xG reference | 0.126382 | 0.404499 | 0.793919 |

The reference has unknown training overlap. These results do not establish statistically significant improvements, performance on future matches, or transfer-recommendation quality. Model JSON contains exact split IDs and calibration counts. The UI always reads persisted measurements; there are no hardcoded performance figures in the application.

## Scope of assurance

Automated tests cover known arithmetic examples, boundary and missing-data behavior, import exposure intervals, audit failures, reproducibility, model leakage checks, API status codes and end-to-end navigation data. Browser checks establish that the controls rendered and returned expected records in the tested environment. They are not exhaustive cross-browser/accessibility testing. Docker and the hosted CI matrix are provided but were not run here. No public deployment was performed.

No supervised recommendation relevance labels, transfer outcomes, league-adjusted ratings or validated tactical causal model are available. Similarity and profile rankings remain explicitly described baselines.

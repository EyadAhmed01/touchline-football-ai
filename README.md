# Touchline — Football Intelligence · World & Egypt

A runnable, local football analytics product that connects match intelligence, transfer-profile recommendations, player similarity and evidence-grounded scouting reports. Uses event records, fixtures and season statistics: **no video, images, tracking or computer vision**.

## Current data and Egypt mode

The app now starts in a **current API workspace** with explicit **World / Egypt** partitions. Egypt is locked to **Egyptian Premier League only**, enforced in both the interface and backend.

- **No-key start:** OpenLigaDB supplies Bundesliga community score updates and tables. TheSportsDB supplies real Egyptian fixtures/results and a partial table; its free responses are limited and are **not guaranteed live**.
- **Egypt live scores and current player stats:** configure an **API-Football Free** key privately on the server using `python3 -m football configure-api` or `APIFOOTBALL_KEY` in the server environment. The app verifies an active Free account, protects the key on the server and refuses paid plans. No credit card is needed for the provider's free account. This account’s full season queries allow 2022–2024; the documented current live feed and fixture-specific statistics work. The backend uses those allowed endpoints for current tracking and explicitly labeled match samples.
- **Match centre:** provider score/status/clock, optional date, polling, source timestamps, stale indicators and fixture details. Supported details include statistics, event timeline and lineups when covered.
- **Recruitment and scouting:** sync real live/recent match observations, or load permitted season-stat pages. Profile ranking, player similarity and exported reports always state which sample they describe. Season totals and match samples are never added together; missing metrics remain absent.
- **Clubs & transfers:** scoped clubs and provider-reported transfer history, with unknown fees preserved.

See **[LIVE_DATA.md](docs/LIVE_DATA.md)** for activation, verified provider limitations, API endpoints, quotas, licensing and model definitions. A free 100-request/day key cannot support round-the-clock 90-second polling plus bulk player ingestion. Touchline shares cache entries, pauses hidden-page polling and stops at a conservative local budget of 90 requests per UTC day.

The historical StatsBomb and synthetic workspaces remain available under **World → Data workspace**. They are never substituted into Egypt mode. No source supplies an unrestricted current Egyptian coordinate pass/pressure stream here; these tactical measures are left unavailable in current mode.

## Run in 20 seconds

Requires **Python 3.10+** and a modern browser. The synthetic walkthrough needs no pip/npm install, API key, CDN, paid service or external LLM. Current API screens use the privately configured free API-Football connection plus keyless free fallbacks.

```sh
cd touchline
python3 -m football serve
```

Open http://127.0.0.1:8000. Current API data is selected by default; choose World → Synthetic demo for a fully offline walkthrough. On Windows use `python` instead of `python3`; if Cairo timezone data is unavailable, install the free `tzdata` package with `python -m pip install tzdata`. The included container installs OS timezone data. If the port is occupied, add `--port 8001`. Stop with Ctrl+C. Run commands from this repository root; this is a source-checkout application, not a standalone pip-distributed package.

The **World → Synthetic demo** workspace uses deterministic synthetic data: four fictional clubs, 44 fictional players and 12 generated matches. Nothing in that workspace is a claim about real football. Demo events are generated in memory from seed 42, so offline startup works even without a data directory. The checked-in demo model is also labeled synthetic. To regenerate its artifact:

```sh
python3 -m football demo
python3 -m football train --dataset demo
```

## Use real public event data

```sh
python3 -m football ingest --competition 43 --season 106 --limit 8
python3 -m football train --dataset real
python3 -m football serve
```

Select **StatsBomb · real data** in the app. Restart the server after importing or replacing data (datasets are cached in memory). The import was verified on eight 2022 World Cup matches. To import the full tournament, use `--limit 64` and retrain. Competition/season IDs are available in the provider's [competitions catalog](https://github.com/hudl/open-data/blob/master/data/competitions.json). A small selection is intentional for a quick reproducible run, and is not representative of a season or transfer market.

**Source:** [StatsBomb Open Data](https://github.com/hudl/open-data), now hosted under Hudl. Acquisition pins revision `4b73468fc5b0f1950f9f66fada70ad3a4f9327cb`. Raw event and lineup files are cached under `data/raw/<revision>/`. The normalized dataset contains source URLs and SHA-256 hashes of the downloaded bytes. Downloads only read provider JSON; 360 data is never requested. Network errors stop import rather than silently substituting synthetic data. The final dataset write is atomic. Re-running uses the cache.

The source code is MIT licensed; **StatsBomb data and logo are not MIT licensed**. Public availability does not make the data unrestricted. See the provider's [README](https://github.com/hudl/open-data#terms--conditions), [license](https://github.com/hudl/open-data/blob/master/LICENSE.pdf), the included `docs/StatsBomb-LICENSE.pdf` and [DATA.md](docs/DATA.md). Attribute StatsBomb and retain the provider logo on published analysis as required by its README. Review provider terms for your intended use. Raw and normalized real data are excluded from Git and the portable archive; imports remain available locally after acquisition.

## Product workflow

1. **Match intelligence:** choose a match; inspect shot locations, cumulative provider xG, pass completion, forward progression, passing origin lanes, passing connections and shot-ending possessions. Both teams' coordinates are oriented toward the attacking goal. Observations link to the raw match source.
2. **Recruitment lab:** select a progressor, ball winner, goal threat or balanced profile. Filter by position, minimum recorded minutes and excluded team. Rankings explain the strongest standardized feature signals. These are *statistical-fit shortlists*, not predictions that a transfer will succeed or be affordable.
3. **Player similarity:** choose a reference player under “Similar to.” Retrieve candidates by standardized per-90 feature distance. The reference must meet the same eligibility filters; it is excluded from results. Click a candidate to open its report.
4. **Scout reports:** deterministic narrative claims cite exact metric values, plus sample raw event identifiers. Export the entire evidence object as JSON. The generator deliberately makes no personality, injury, contract, price or off-ball assertions. It is a grounded natural-language baseline, **not an LLM**.
5. **Model evaluation:** inspect chronological held-out shot performance, constant-probability baseline, provider reference, calibration bins, coefficients and split membership. Models are trained from this dataset, not invented or claimed state-of-the-art.

## Tests and evaluation

```sh
python3 -m football audit --dataset demo
python3 -m football audit --dataset real  # after ingestion
python3 -m unittest discover -s tests -v
python3 -m football train --dataset demo
python3 -m football train --dataset real  # after ingestion
```

Tests cover metric arithmetic, pass progression boundaries, missing data, duplicate IDs, invalid coordinates, filter/self-exclusion behavior, exact narrative evidence, feature leakage, match-disjoint evaluation, API errors and a complete shortlist-to-report flow. GitHub Actions runs Python 3.10, 3.12 and 3.14; locally verified on Python 3.14. Docker support is included but was not executed in this environment.

The logistic xG baseline uses shot distance, goal opening angle and header indicator, with fixed L2 regularization. No goal outcome or provider xG is used as an input. Train on the earliest 75% of matches by date/ID; hold out the rest. Metrics are Brier score, log loss, ROC AUC (null for one-class samples) and calibration bins. A smoothed training goal prevalence is the constant baseline. Provider xG is a reference with unknown training overlap. See [METHODS.md](docs/METHODS.md) and [VALIDATION.md](docs/VALIDATION.md) and [live-extension validation](docs/VALIDATION-v2.md) for definitions, measured results and limitations.

Similarity and profile ranking are transparent unsupervised/heuristic baselines. There are no transfer-success labels or expert relevance judgments, so no fabricated accuracy, NDCG or transfer ROI is reported. Evaluate these with expert-labeled candidate relevance and longitudinal outcomes before operational use.

## API

All responses are JSON; pass `dataset=demo` (default) or `dataset=real`. Errors use `{ "error": "message" }` with status 400, 404 or 409.

| Endpoint | Parameters / result |
|---|---|
| `GET /api/health` | Service health |
| `GET /api/datasets` | Available workspace identifiers |
| `GET /api/overview` | Dataset provenance, match catalog, counts |
| `GET /api/players` | Aggregates, per-90 features, exposure and example evidence |
| `GET /api/match` | `id`; team metrics, shot maps, sequence summaries |
| `GET /api/rank` | `profile`, optional `target`, `min_minutes`, `position`, `exclude_team` |
| `GET /api/report` | `id`; grounded narrative and supporting values |
| `GET /api/model` | Persisted model evaluation; 409 if untrained |

Example: `http://127.0.0.1:8000/api/rank?dataset=demo&profile=Progressor&min_minutes=90`.

## Architecture

```text
Pinned StatsBomb event + lineup JSON     Seeded synthetic event generator
                 |                                      |
          normalize + provenance                 separate demo workspace
                 +-------------------+------------------+
                                     |
                        shared analytical features
                       /             |             \
            match patterns    player profiles     shot samples
                                 |                    |
                        ranking / similarity    train / held-out eval
                                 |
                        grounded scout narrative
                                     |
                    read-only Python HTTP API → vanilla JS UI
```

- `football/providers.py`: free-only provider clients, private key verification, durable cache and request budgets.
- `football/live.py`: World/Egypt scoping, live fixtures, tables, clubs, current player profiles and reports.
- `web/live.js`: current-data interface and visible-page polling. The website has no API-key form or credential-configuration page.
- `football/data.py`: acquisition, schema normalization, exposure and synthetic generation.
- `football/analytics.py`: shared metrics, retrieval and report grounding.
- `football/ml.py`: training, model artifact, held-out scoring.
- `football/server.py`: local JSON API and static-file server.
- `web/`: responsive frontend with local SVG charts and no external runtime.
- `tests/`: deterministic unit and HTTP integration tests.

Optional container: `docker build -t touchline .` then `docker run --rm -p 127.0.0.1:8000:8000 touchline`. The image includes the demo and live provider integrations. To use your own free key, pass `--env-file .env` when starting the container. Cache data lives under `/app/data`; use a writable volume there for persistence. This read-only local research server is not a production multi-user service: it has no authentication, persistent user accounts, upload pipeline, or deployment hardening. Keep its default loopback bind.

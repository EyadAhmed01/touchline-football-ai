# Metric and model definitions

## Tactical features

- Pass completion = completed passes / all Pass events; undefined for zero attempts.
- Progressive passes = completed Pass events with end x minus start x >=15 on the provider's 120×80 pitch. This is an explicit forward-gain heuristic, not a universal industry definition. It excludes lateral and backward passes and does not imply line breaking.
- Lane shares = pass attempts with start y in [0,80/3), [80/3,160/3), [160/3,80]. Denominator is located pass attempts. Both teams' provider coordinates are attack-oriented.
- Passing connections = completed passes grouped by passer and recipient ID.
- Shot-ending possessions = provider possession groups that contain a shot, ranked by summed observed provider xG. No causal claims are made about how chances arose.
- Pressures, recoveries, carries and shots are event counts. A Pressure event is not a successful tackle.
- xG = sum of provider shot xG values where present. Demo xG uses a documented synthetic distance-based probability in the generator.
- Per 90 = count × 90 / recorded minutes. Minutes sum provider lineup position intervals, including added time; open-ended intervals end at the last non-shootout event minute. A player can therefore exceed 90 recorded minutes in a match. This convention differs from regulation-only denominators.

## Similarity and ranking

Use `[passes, progressive passes, carries, pressures, recoveries, shots, xG]` per 90. Eligible cohort = minutes threshold and optional exact first-position filter. Standardize each feature using cohort mean and population standard deviation; constant features use scale 1. Team exclusion removes results after scaling, so excluding a team does not redefine the comparison distribution.

Similarity = `1 / (1 + sqrt(mean((z_candidate - z_target)^2)))`. Self is excluded. Score 1 means identical feature vectors, not identical ability. Goalkeepers and outfield players should generally be compared within a position; the UI exposes that filter. No attempt is made to remove team style, competition strength, era or sample-size noise. Minimum minutes is an exposure filter, not a confidence bound.

Fit = weighted mean of z-scores using the profile weights below. Scores are relative and may be negative. Reasons show the candidate's three highest standardized feature values (not necessarily the largest profile-weight contributions).

| Profile | Passes | Progressive | Carries | Pressures | Recoveries | Shots | xG |
|---|---:|---:|---:|---:|---:|---:|---:|
| Progressor | 1 | 3 | 2 | 0 | 0 | 0 | 0 |
| Ball winner | 0 | 0 | 0 | 2 | 3 | 0 | 0 |
| Goal threat | 0 | 0 | 1 | 0 | 0 | 2 | 3 |
| Balanced | 1 | 1 | 1 | 1 | 1 | 1 | 1 |

These expert-style weights are design assumptions, not learned causal effects. Ranking has no labeled transfer outcome evaluation. Next evaluation: collect blinded expert candidate judgments, evaluate NDCG@k against random/role-only retrieval, and bootstrap matches to assess rank instability. Do not claim recommendation accuracy from internal consistency tests.

## xG learning baseline

Outcome: whether a located non-shootout shot is a goal. Features: bias, goal-centre distance /120, angle subtended by goalposts /pi, header indicator. Goalposts are approximated at y=36 and44 on the 80-unit width. This is a simplified geometry baseline, without keeper/defender positions.

Model: logistic regression, full-batch gradient descent (1800 steps, learning rate .4), L2 .002 on non-intercept coefficients. Initialization uses Laplace-smoothed training goal prevalence. Features have fixed scaling, so no transformation learns from the test set. Earliest floor(0.75×matches) matches train (minimum two); remaining matches test. Same-day ordering uses match ID, so this is date-ordered rather than a guarantee about kick-off ordering. Hyperparameters are fixed, not selected by test performance.

The artifact records train/test IDs, weights, source revision and evaluation. The server rejects a stale model if match membership or revision differs. Changing preprocessing code requires manual retraining. ROC AUC uses average tie ranks, Brier and log loss use all test shots, and 0.2-wide calibration bins show sample counts. Provider xG is shown separately because its training provenance is unavailable.

## Grounded narrative baseline

Reports are deterministic language templates over aggregate values. Each claim has a metric evidence object and illustrative event pointers. Templates are intentionally limited to observed quantities. They do not infer talent, causality, temperament, health, market price or suitability outside the selected sample. This avoids hallucination without requiring an external LLM. An LLM extension should accept only validated evidence objects, preserve citations and reject unsupported claims; it is not implemented or implied here.

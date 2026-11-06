# Scouting and tactics methods

## Recruitment AI v2

Recruitment AI fits its cohort statistics to the current FPL response; it has no hidden pretrained football corpus. Each role lens declares eligible broad provider positions and feature weights. Per-90 features are robustly centered by the cohort median and scaled by the interquartile range, with standard deviation as a zero-IQR fallback. Values are clipped to four scaled units to limit a single outlier's effect.

Player similarity is weighted Euclidean distance over these scaled vectors, displayed as `100 / (1 + distance)`. Missing values are median-imputed for the calculation and reduce the separately displayed evidence-strength score. Transfer recommendations combine role fit, price value, provider availability and evidence strength with weights shown in the interface and API. Automated scout prose is assembled only from calculated percentiles and exact provider values returned in each claim's evidence object.

The Vacancy Brief is the manager-facing default. It accepts formation and style as declared context, but does not use them to change player weights because the provider has no tracking, exact-position, passing, pace or pressing evidence. The manager explicitly selects one role lens. Players are ranked by the favorable percentile of that role index after hard minimum-minutes, provider-status, club and maximum-FPL-price-proxy filters. Evidence strength and availability are displayed separately and do not affect the Vacancy Brief ranking. Each result includes exact per-90 evidence, favorable cohort percentiles, role weights, provider provenance and unmeasured requirements for staff review.

FPL price is not a transfer fee, valuation, wage or affordability estimate. Provider availability is not an independent medical assessment.

The role label is a model lens rather than an asserted real position. FPL identifies only goalkeeper, defender, midfielder and forward. The models do not contain preferred foot, event-level progression, team possession, league adjustment, contracts, wages, fees, medical history, personality, video or tracking data.

## Player ranking

The user selects one of ten role lenses, a club, availability state and minimum playing time. A player enters the cohort only when their broad provider position is eligible for the role and every required metric is present. Each metric is converted to a per-90 rate, standardized with the filtered cohort mean and population standard deviation, and combined with the visible role weights. Constant features use scale 1.

The display score maps the weighted z-score range into a bounded 5–95 scale around 50. It is useful for ordering within the current filters; it is not a universal grade. Changing the filters changes the comparison cohort and therefore can change a player's score.

Player dossiers quote provider totals and calculated rates, show cohort percentiles, label the strongest and lowest relative areas, surface availability and set-piece orders, and provide verification questions for staff. The shortlist is stored locally in the browser. Two-player comparison uses the same normalized source records. Narrative text is a fixed template over those values and makes no hidden claims about mentality, exact detailed position, tactical intelligence, health, market value or future output.

## Tactics sandbox

Each of 16 formations has fixed 0–10 attributes for width, midfield presence, rest defence, pressing capacity, box occupation and compactness. The selected style, mentality, build-up, tempo, width, defensive line, transition and chance-creation instructions add or subtract explicit modifiers. The opponent profile is compared on eight axes, each clamped to 0–100 with 50 as neutral inside this rule set.

Recommendations are deterministic rules triggered by the opponent formation/style and weak modeled axes. The style stress test reruns the same model for every available style and ranks the average of the eight axes. Phase instructions, unit responsibilities, opposition instructions, training-week priorities and game-state adaptations are chosen from the same visible setup.

The tactical optimizer searches 10,800 combinations for the selected formation, mentality and tempo: 16 game styles × five build-up structures × three widths × three defensive lines × three transition behaviors × five chance-creation instructions. It scores the mean of eight structural axes, subtracts a dispersion penalty, and penalizes plans whose weakest axis is below 45. Stability is the frequency of each choice among the top 100 plans.

The sandbox is for structured discussion and scenario exploration. It has no learned outcome label or calibration against match results, and it omits personnel, game state, fatigue, set pieces and tracking. Its output is labeled as a hypothesis rather than a prediction.

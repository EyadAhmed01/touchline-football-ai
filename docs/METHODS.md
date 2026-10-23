# Scouting and tactics methods

## Player ranking

The user selects a role, position, club and minimum playing time. A player enters the cohort only when every metric required by that role is present. Each metric is converted to a per-90 rate, standardized with the filtered cohort mean and population standard deviation, and combined with the visible role weights. Constant features use scale 1.

The display score maps the weighted z-score range into a bounded 5–95 scale around 50. It is useful for ordering within the current filters; it is not a universal grade. Changing the filters changes the comparison cohort and therefore can change a player's score.

Player cards quote provider totals and calculated rates. Narrative text is a fixed template over those values. It makes no hidden claims about mentality, tactical intelligence, health, market value or future output.

## Tactics sandbox

Each formation has fixed 0–10 attributes for width, midfield presence, rest defence, pressing capacity and box occupation. The selected approach adds or subtracts explicit modifiers. The opponent profile is compared on five axes, each clamped to 0–100 with 50 as neutral inside this rule set.

Recommendations are deterministic rules triggered by the opponent formation/style and weak modeled axes. The approach comparison reruns the same model for every available approach and ranks the average of the five axes.

The sandbox is for structured discussion and scenario exploration. It has no learned outcome label or calibration against match results, and it omits personnel, game state, fatigue, set pieces and tracking. Its output is labeled as a hypothesis rather than a prediction.

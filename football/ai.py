"""Explainable, dependency-free ML services for current FPL player records.

The models use robustly scaled per-90 vectors, weighted nearest neighbours and
multi-objective ranking. They never invent attributes absent from the source.
"""
import math
import statistics


ROLE_SPECS = {
    "Goalkeeper — shot stopper": ({"Goalkeeper"}, {"saves": .32, "clean_sheets": .22, "xgc": -.12, "bps": .18, "points": .16}),
    "Centre-back (CB)": ({"Defender"}, {"defensive": .25, "cbi": .24, "clean_sheets": .14, "recoveries": .13, "tackles": .10, "influence": .08, "bps": .06}),
    "Full-back (LB/RB)": ({"Defender"}, {"xa": .22, "assists": .12, "creativity": .18, "defensive": .15, "recoveries": .12, "tackles": .08, "points": .13}),
    "Wing-back (LWB/RWB)": ({"Defender"}, {"xgi": .22, "xa": .18, "creativity": .17, "threat": .14, "defensive": .10, "recoveries": .08, "points": .11}),
    "Holding midfielder (6)": ({"Midfielder"}, {"defensive": .26, "recoveries": .23, "tackles": .15, "influence": .14, "bps": .12, "points": .10}),
    "Central midfielder (8)": ({"Midfielder"}, {"influence": .18, "creativity": .18, "defensive": .14, "recoveries": .13, "xgi": .14, "bps": .10, "points": .13}),
    "Attacking midfielder (10)": ({"Midfielder"}, {"xa": .25, "creativity": .22, "xgi": .19, "assists": .10, "threat": .10, "influence": .14}),
    "Winger / inside forward": ({"Midfielder", "Forward"}, {"xgi": .22, "xg": .18, "xa": .14, "threat": .18, "goals": .10, "creativity": .10, "points": .08}),
    "Striker — all-round 9": ({"Forward"}, {"xg": .27, "goals": .22, "xgi": .14, "threat": .18, "influence": .08, "points": .11}),
    "Striker — creator 9": ({"Forward"}, {"xgi": .22, "xa": .22, "assists": .13, "creativity": .18, "influence": .13, "points": .12}),
}

FORMATIONS = (
    "4-3-3", "4-2-3-1", "4-1-4-1", "4-4-2", "4-4-2 diamond", "4-2-2-2",
    "4-3-2-1", "3-4-3", "3-4-2-1", "3-5-2", "5-3-2", "5-4-1", "4-5-1",
    "4-2-4", "3-4-1-2", "3-1-4-2",
)

TACTICAL_STYLES = (
    "Balanced", "Possession", "Vertical possession", "Wide overloads", "Central overloads",
    "Direct", "Counter", "High press", "Mid-block trap", "Low block", "Aggressive full-backs",
    "Rest-defence first", "Gegenpress", "Patient circulation", "Early crossing", "Route one",
)

STYLE_REVIEW_GAPS = {
    "Possession": ["passing security under pressure", "receiving orientation", "positional discipline"],
    "Vertical possession": ["line-breaking passing", "receiving between lines", "decision speed"],
    "Wide overloads": ["touchline combinations", "crossing location and quality", "weak-side timing"],
    "Central overloads": ["press resistance", "combination play in traffic", "space recognition"],
    "Direct": ["aerial duel quality", "first-contact retention", "second-ball reactions"],
    "Counter": ["sprint speed", "ball carrying into space", "transition decision-making"],
    "High press": ["pressing actions", "repeat sprint capacity", "trigger recognition"],
    "Mid-block trap": ["block discipline", "pressing-trigger recognition", "cover-shadow use"],
    "Low block": ["box defending", "line discipline", "aerial duel quality"],
    "Aggressive full-backs": ["recovery speed", "overlap timing", "one-versus-one defending"],
    "Rest-defence first": ["defensive positioning", "counter-control decisions", "cover distances"],
    "Gegenpress": ["counterpress actions", "repeat sprint capacity", "reaction after turnovers"],
    "Patient circulation": ["passing security", "tempo control", "off-ball rotations"],
    "Early crossing": ["crossing quality by zone", "box movement", "aerial duel quality"],
    "Route one": ["aerial duel quality", "hold-up play", "second-ball reactions"],
    "Balanced": ["role execution in video", "off-ball positioning", "decision-making under pressure"],
}

LABELS = {
    "goals":"goals", "assists":"assists", "xg":"expected goals", "xa":"expected assists",
    "xgi":"expected goal involvement", "points":"FPL points", "creativity":"creativity",
    "threat":"threat", "influence":"influence", "defensive":"defensive contribution",
    "cbi":"clearances, blocks and interceptions", "recoveries":"recoveries", "tackles":"tackles",
    "clean_sheets":"clean sheets", "xgc":"expected goals conceded", "saves":"saves", "bps":"bonus-system score",
}


def _finite(value):
    return isinstance(value, (int, float)) and math.isfinite(value)


def _percentile(values, value, high=True):
    if not values:
        return 50
    if len(values)==1:return 50
    below=sum(v<value for v in values)
    tied=sum(v==value for v in values)
    # Midrank maps unique minima/maxima to 0/100 and all-tied cohorts to 50.
    rank=(below+max(0,tied-1)/2)/(len(values)-1)
    return round(100*(rank if high else 1-rank))


def _ordinal(value):
    suffix = "th" if 10 <= value % 100 <= 20 else {1:"st", 2:"nd", 3:"rd"}.get(value % 10, "th")
    return f"{value}{suffix}"


def _cohort(players, role, min_minutes=270):
    if role not in ROLE_SPECS:
        raise ValueError("Unknown role lens")
    positions, weights = ROLE_SPECS[role]
    rows = [p for p in players if p.get("position") in positions and (p.get("minutes") or 0) >= min_minutes]
    if len(rows) < 2:
        raise ValueError("The selected role and minutes threshold need at least two eligible players")
    metrics = list(weights)
    centres, scales = {}, {}
    for metric in metrics:
        values = [p.get("rates", {}).get(metric) for p in rows]
        values = [v for v in values if _finite(v)]
        centre = statistics.median(values) if values else 0.0
        if len(values) > 1:
            ordered = sorted(values)
            lo = ordered[round((len(ordered)-1)*.25)]
            hi = ordered[round((len(ordered)-1)*.75)]
            scale = hi-lo
            if scale == 0:
                scale = statistics.pstdev(values) or 1.0
        else:
            scale = 1.0
        centres[metric], scales[metric] = centre, scale
    vectors = {}
    missing = {}
    for p in rows:
        vector, count = {}, 0
        for metric in metrics:
            value = p.get("rates", {}).get(metric)
            if not _finite(value):
                value, count = centres[metric], count+1
            vector[metric] = max(-4, min(4, (value-centres[metric])/scales[metric]))
        vectors[p["id"]], missing[p["id"]] = vector, count
    return rows, metrics, weights, vectors, missing


def _distance(a, b, weights):
    total = sum(abs(v) for v in weights.values()) or 1
    return math.sqrt(sum(abs(weights[k])*(a[k]-b[k])**2 for k in weights)/total)


def _archetype(vector):
    groups = {
        "Goal threat":{"goals","xg","xgi","threat"},
        "Chance creator":{"assists","xa","creativity"},
        "Ball winner":{"defensive","tackles","recoveries","cbi"},
        "Game influence":{"influence","bps","points"},
        "Shot prevention":{"saves","clean_sheets","xgc"},
    }
    scores = {name:sum(vector.get(k, 0) * (-1 if k == "xgc" else 1) for k in keys)/max(1, len(keys & set(vector))) for name, keys in groups.items() if keys & set(vector)}
    return max(scores, key=scores.get) if scores else "Balanced profile"


def _evidence_strength(player, missing, feature_count):
    sample = min(1.0, math.sqrt(max(0, player.get("minutes", 0))/1350))
    completeness = 1-missing/max(1, feature_count)
    score = round(100*(.7*sample+.3*completeness))
    label = "high" if score >= 80 else "medium" if score >= 55 else "low"
    return {"score":score, "label":label, "minutes":player.get("minutes", 0), "missing_features":missing}


def similarity(players, target_id, role, min_minutes=270, limit=8):
    rows, metrics, weights, vectors, missing = _cohort(players, role, min_minutes)
    target = next((p for p in rows if p["id"] == str(target_id)), None)
    if target is None:
        raise ValueError("Target player is outside the eligible role cohort")
    ranked = []
    for player in rows:
        if player["id"] == target["id"]:
            continue
        distance = _distance(vectors[target["id"]], vectors[player["id"]], weights)
        similarity_score = round(100/(1+distance), 1)
        differences = sorted(metrics, key=lambda k:abs(vectors[target["id"]][k]-vectors[player["id"]][k]))
        ranked.append({
            "player":_summary(player), "similarity":similarity_score, "distance":round(distance, 3),
            "archetype":_archetype(vectors[player["id"]]),
            "closest_dimensions":[{"metric":k, "label":LABELS[k], "target_per90":target["rates"].get(k), "candidate_per90":player["rates"].get(k)} for k in differences[:3]],
            "evidence_strength":_evidence_strength(player, missing[player["id"]], len(metrics)),
        })
    ranked.sort(key=lambda x:(-x["similarity"], -x["player"]["minutes"], x["player"]["name"]))
    return {"model":"Robust-scaled weighted k-nearest neighbours", "role":role, "target":_summary(target), "features":list(weights), "weights":weights, "cohort_size":len(rows), "results":ranked[:max(1, min(int(limit), 20))], "limitations":_limitations(role)}


def transfers(players, role, min_minutes=270, max_price=30, exclude_team="", limit=12):
    rows, metrics, weights, vectors, missing = _cohort(players, role, min_minutes)
    fit_raw = {p["id"]:sum(weights[k]*vectors[p["id"]][k] for k in metrics) for p in rows}
    fit_values = list(fit_raw.values())
    prices = [p.get("price", 0) for p in rows]
    candidates = []
    for player in rows:
        if exclude_team and player.get("team") == exclude_team:
            continue
        if player.get("price", 0) > max_price:
            continue
        fit = _percentile(fit_values, fit_raw[player["id"]])
        value = _percentile(prices, player.get("price", 0), high=False)
        available = 100 if player.get("status") == "a" else max(0, player.get("chance_next_round") or 25)
        evidence = _evidence_strength(player, missing[player["id"]], len(metrics))
        score = round(.58*fit+.14*value+.12*available+.16*evidence["score"])
        top = sorted(metrics, key=lambda k:weights[k]*vectors[player["id"]][k], reverse=True)[:3]
        candidates.append({
            "player":_summary(player), "recommendation_score":score, "role_fit_percentile":fit,
            "value_percentile":value, "availability_score":round(available), "evidence_strength":evidence,
            "archetype":_archetype(vectors[player["id"]]),
            "reasons":[{"metric":k, "label":LABELS[k], "per90":player["rates"].get(k), "cohort_index":round(vectors[player["id"]][k], 2)} for k in top],
        })
    candidates.sort(key=lambda x:(-x["recommendation_score"], -x["role_fit_percentile"], -x["player"]["minutes"]))
    return {"model":"Explainable multi-objective transfer ranker", "role":role, "cohort_size":len(rows), "constraints":{"min_minutes":min_minutes, "max_price":max_price, "excluded_team":exclude_team or None}, "score_formula":{"role_fit":.58,"price_value":.14,"provider_availability":.12,"evidence_strength":.16}, "results":candidates[:max(1, min(int(limit), 50))], "limitations":_limitations(role)}


def recruitment_brief(players, role, formation, style, min_minutes=270, max_fpl_price=30,
                      exclude_team="", availability="all", limit=8):
    """Rank one declared vacancy without treating tactical context as observed evidence."""
    if formation not in FORMATIONS:raise ValueError("Unknown formation")
    if style not in TACTICAL_STYLES:raise ValueError("Unknown tactical style")
    if availability not in {"all", "available"}:raise ValueError("Unknown provider availability filter")
    rows, metrics, weights, vectors, missing = _cohort(players, role, min_minutes)
    fit_raw = {p["id"]:sum(weights[k]*vectors[p["id"]][k] for k in metrics) for p in rows}
    fit_values = list(fit_raw.values())
    metric_values = {metric:[p["rates"].get(metric) for p in rows if _finite(p["rates"].get(metric))] for metric in metrics}
    candidates=[]
    for player in rows:
        if exclude_team and player.get("team")==exclude_team:continue
        if player.get("price",0)>max_fpl_price:continue
        if availability=="available" and player.get("status")!="a":continue
        evidence=_evidence_strength(player,missing[player["id"]],len(metrics))
        dimensions=[]
        for metric in metrics:
            value=player.get("rates",{}).get(metric)
            percentile=_percentile(metric_values[metric],value,high=weights[metric]>=0) if _finite(value) else None
            dimensions.append({
                "metric":metric,"label":LABELS[metric],"per90":value,"favorable_percentile":percentile,
                "weight":weights[metric],"cohort_index":round(vectors[player["id"]][metric],2),
            })
        measured=[d for d in dimensions if d["favorable_percentile"] is not None]
        supporting=sorted(measured,key=lambda d:(-d["favorable_percentile"],-abs(d["weight"]),d["metric"]))[:3]
        questions=sorted(measured,key=lambda d:(d["favorable_percentile"],-abs(d["weight"]),d["metric"]))[:2]
        candidates.append({
            "player":_summary(player),
            "ranking_index":_percentile(fit_values,fit_raw[player["id"]]),
            "evidence_strength":evidence,
            "dimensions":dimensions,
            "supporting_evidence":supporting,
            "review_questions":questions,
        })
    candidates.sort(key=lambda x:(-x["ranking_index"],-x["evidence_strength"]["score"],-x["player"]["minutes"],x["player"]["name"]))
    normalized=sum(abs(value) for value in weights.values()) or 1
    requirements=[{"metric":metric,"label":LABELS[metric],"direction":"lower is favorable" if weights[metric]<0 else "higher is favorable","weight_percent":round(abs(weights[metric])*100/normalized)} for metric in sorted(metrics,key=lambda k:-abs(weights[k]))]
    return {
        "model":"Formation-aware vacancy brief","model_version":"recruitment-brief-v1",
        "decision_context":{"formation":formation,"style":style,"role_lens":role},
        "context_effect":"Formation and style are manager-declared context. They do not alter the statistical ranking.",
        "constraints":{"min_minutes":min_minutes,"max_fpl_price_proxy":max_fpl_price,"excluded_team":exclude_team or None,"provider_availability":availability},
        "ranking_method":"Favorable percentile of the existing role-lens index; evidence, provider availability and FPL price are not blended into football fit.",
        "role_requirements":requirements,"cohort_size":len(rows),"returned_count":min(len(candidates),max(1,min(int(limit),20))),
        "results":candidates[:max(1,min(int(limit),20))],
        "staff_verification_required":STYLE_REVIEW_GAPS[style]+["exact position and preferred side", "medical and contract information"],
        "limitations":_limitations(role)+[
            "Formation and style are descriptive manager context, not measured evidence about a player.",
            "FPL price is a fantasy-game comparison proxy, not a transfer fee, wage, valuation or affordability estimate.",
            "Provider availability is not an independent medical assessment.",
        ],
    }


def report(players, player_id, role, min_minutes=270):
    rows, metrics, weights, vectors, missing = _cohort(players, role, min_minutes)
    player = next((p for p in rows if p["id"] == str(player_id)), None)
    if player is None:
        raise ValueError("Player is outside the eligible role cohort")
    peers = similarity(players, player_id, role, min_minutes, 3)["results"]
    percentiles = {}
    for metric in metrics:
        values = [p["rates"].get(metric) for p in rows if _finite(p["rates"].get(metric))]
        value = player["rates"].get(metric)
        percentiles[metric] = _percentile(values, value, high=weights[metric] >= 0) if _finite(value) else None
    ordered = sorted((k for k in metrics if percentiles[k] is not None), key=lambda k:percentiles[k], reverse=True)
    strengths, questions = ordered[:3], ordered[-2:]
    claims = []
    for metric in strengths:
        claims.append({"type":"measured strength", "text":f"{LABELS[metric].capitalize()} is at the {_ordinal(percentiles[metric])} favorable percentile of this eligible role cohort ({player['rates'][metric]:.2f} per 90).", "evidence":{"metric":metric,"per90":player["rates"][metric],"percentile":percentiles[metric],"cohort_size":len(rows)}})
    for metric in questions:
        claims.append({"type":"review question", "text":f"Review {LABELS[metric]} in video and role context: the current value is {player['rates'][metric]:.2f} per 90 ({_ordinal(percentiles[metric])} favorable percentile).", "evidence":{"metric":metric,"per90":player["rates"][metric],"percentile":percentiles[metric],"cohort_size":len(rows)}})
    return {"model":"Evidence-grounded scouting narrative", "player":_summary(player), "role":role, "archetype":_archetype(vectors[player["id"]]), "evidence_strength":_evidence_strength(player, missing[player["id"]], len(metrics)), "claims":claims, "nearest_peers":peers, "source_fields_only":True, "limitations":_limitations(role)}


def model_card():
    return {"name":"Touchline Recruitment AI v2", "tasks":["formation-aware vacancy brief","role-fit ranking","player similarity","transfer recommendation","grounded scouting narrative"], "training":"No hidden training corpus. Models fit robust cohort statistics to the current FPL response at request time.", "features":"Provider totals converted to per-90 rates when minutes are positive; missing values are median-imputed for vector distance and disclosed in evidence strength.", "validation":"Deterministic unit tests cover target exclusion, constraints, evidence traceability and missing values. Football validity still requires multi-season back-testing and expert review.", "not_included":["match video or tracking data","exact CB/LB/RB role labels","age when absent","preferred foot","contract, wages or fee","medical diagnosis","future performance or transfer-success prediction"]}


def _summary(player):
    return {k:player.get(k) for k in ("id","name","short_name","team","position","minutes","starts","status","chance_next_round","price","form","points_per_game")}


def _limitations(role):
    return [
        "The role is an analytical lens; FPL supplies only broad goalkeeper, defender, midfielder and forward classes.",
        "Scores are relative to the current eligible Premier League cohort and change with filters and provider updates.",
        "Per-90 features are not adjusted for team possession, opposition strength, tactics or game state.",
        "This model does not predict future performance, medical availability, transfer fee or tactical adaptation.",
    ]

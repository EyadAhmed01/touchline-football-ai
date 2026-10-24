"""Versioned, provenance-preserving event ingestion. No tracking/video input."""
import hashlib
import json
import math
import random
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REVISION = '4b73468fc5b0f1950f9f66fada70ad3a4f9327cb'
BASE = f'https://raw.githubusercontent.com/hudl/open-data/{REVISION}'

def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2))
    temp.replace(path)

def fetch(path, cache):
    dest = Path(cache) / path
    if not dest.exists():
        with urllib.request.urlopen(f'{BASE}/{path}', timeout=60) as r:  # nosec B310
            raw = r.read()
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(raw)
    raw = dest.read_bytes()
    return json.loads(raw), {'url': f'{BASE}/{path}', 'sha256': hashlib.sha256(raw).hexdigest()}

def normalize(events, match_id):
    result, ids = [], set()
    for e in events:
        if e['id'] in ids:
            raise ValueError('Duplicate event id')
        ids.add(e['id'])
        if e.get('period', 1) > 4:  # exclude penalty shootouts
            continue
        kind = e['type']['name']
        loc = e.get('location')
        if loc and (not all(math.isfinite(v) for v in loc[:2]) or not 0 <= loc[0] <= 120 or not 0 <= loc[1] <= 80):
            raise ValueError(f'Invalid location: {loc}')
        detail = e.get(kind.lower(), {})
        result.append({'id': e['id'], 'match_id': match_id, 'type': kind,
            'minute': e.get('minute', 0) + e.get('second', 0) / 60,
            'team': e.get('team', {}).get('name'), 'player_id': str(e.get('player', {}).get('id', '')),
            'player': e.get('player', {}).get('name'), 'position': e.get('position', {}).get('name', 'Unknown'),
            'location': loc, 'end': detail.get('end_location'),
            'complete': kind == 'Pass' and 'outcome' not in detail,
            'goal': kind == 'Shot' and detail.get('outcome', {}).get('name') == 'Goal',
            'xg': detail.get('statsbomb_xg') if kind == 'Shot' else None,
            'body': detail.get('body_part', {}).get('name', ''),
            'possession': e.get('possession'), 'recipient': str(detail.get('recipient', {}).get('id', '')),
            'under_pressure': e.get('under_pressure', False)})
    return result

def ingest(competition=43, season=106, limit=8, output=None):
    if limit < 1:
        raise ValueError('limit must be positive')
    cache = ROOT / 'data' / 'raw' / REVISION
    matches, source = fetch(f'data/matches/{competition}/{season}.json', cache)
    selected = sorted(matches, key=lambda m: (m['match_date'], m['match_id']))[:limit]
    output_matches, sources = [], [source]
    for m in selected:
        mid = str(m['match_id'])
        raw, provenance = fetch(f'data/events/{mid}.json', cache)
        lineups, lp = fetch(f'data/lineups/{mid}.json', cache)
        sources.extend([provenance, lp])
        ev = normalize(raw, mid)
        players = []
        for team in lineups:
            for p in team['lineup']:
                positions = p.get('positions', [])
                # Provider intervals account for substitutions and dismissals; added time included.
                minutes = 0
                def clock(s):
                    mm, ss = s.split(':')
                    return int(mm) + float(ss) / 60
                for pos in positions:
                    start = clock(pos['from'])
                    end = clock(pos['to']) if pos.get('to') else max((e['minute'] for e in ev), default=start)
                    minutes += max(0, end - start)
                if minutes:
                    players.append({'id': str(p['player_id']), 'name': p['player_name'], 'team': team['team_name'],
                        'position': positions[0]['position'], 'minutes': minutes})
        output_matches.append({'id': mid, 'date': m['match_date'], 'home': m['home_team']['home_team_name'],
            'away': m['away_team']['away_team_name'], 'competition': m['competition']['competition_name'],
            'players': players, 'events': ev, 'source': provenance['url']})
        print(f'Imported {mid}: {output_matches[-1]["home"]} vs {output_matches[-1]["away"]}')
    dataset = {'schema': 1, 'kind': 'real', 'label': 'StatsBomb Open Data', 'revision': REVISION,
        'sources': sources, 'matches': output_matches,
        'notice': 'Source: StatsBomb. Public research data subject to provider terms. Selected historical matches, not a live scouting database.'}
    write_json(output or ROOT / 'data/real.json', dataset)
    return dataset

def demo():
    rng = random.Random(42)  # nosec B311
    teams = ['Harbour Athletic', 'Northbank FC', 'Atlas United', 'Cedar City']
    matches = []
    roles = ['Goalkeeper', 'Centre Back', 'Centre Back', 'Left Back', 'Right Back', 'Defensive Midfield', 'Centre Midfield', 'Centre Midfield', 'Left Wing', 'Right Wing', 'Centre Forward']
    for n in range(12):
        a, b = n % 4, (n % 4 + 1 + n // 4) % 4
        if a == b: b = (a + 1) % 4
        players = [{'id': f'demo-{t}-{i}', 'name': f'{["Harbour", "Northbank", "Atlas", "Cedar"][t]} Player {i+1:02}', 'team': teams[t], 'position': roles[i], 'minutes': 90} for t in (a,b) for i in range(11)]
        events = []
        for j in range(700):
            p = rng.choice(players)
            kind = rng.choices(['Pass', 'Carry', 'Pressure', 'Ball Recovery', 'Shot'], [60, 18, 10, 8, 4])[0]
            x, y = rng.uniform(5,115), rng.uniform(2,78)
            if kind == 'Shot': x, y = rng.uniform(88,119), rng.uniform(22,58)
            ex, ey = min(120,max(0,x+rng.uniform(-12,30))), min(80,max(0,y+rng.uniform(-18,18)))
            probability = 1/(1+math.exp(1.0 + math.hypot(120-x,40-y)*0.11))
            events.append({'id': f'demo-{n}-{j}', 'match_id': f'demo-{n}', 'type': kind, 'minute': j*90/700,
                'team': p['team'], 'player_id': p['id'], 'player': p['name'], 'position': p['position'],
                'location': [x,y], 'end': [ex,ey], 'complete': kind == 'Pass' and rng.random() < .8,
                'goal': kind == 'Shot' and rng.random() < probability, 'xg': probability if kind == 'Shot' else None,
                'body': 'Right Foot', 'possession': j//5, 'recipient': rng.choice([q['id'] for q in players if q['team'] == p['team'] and q['id'] != p['id']]), 'under_pressure': False})
        matches.append({'id': f'demo-{n}', 'date': f'2025-01-{n+1:02}', 'home': teams[a], 'away': teams[b],
            'competition': 'Synthetic demonstration league', 'players': players, 'events': events, 'source': 'Synthetic generator, seed 42; no real-world claims'})
    return {'schema': 1, 'kind': 'demo', 'label': 'SYNTHETIC DEMO', 'revision': 'demo-v1-seed42', 'sources': [], 'matches': matches,
        'notice': 'All players, teams and events are synthetic. Values demonstrate functionality only; they are not evidence about real football.'}

def load(kind='demo'):
    if kind not in ('demo','real'): raise ValueError('dataset must be demo or real')
    if kind == 'demo': return demo()
    p = ROOT / 'data/real.json'
    if not p.exists(): raise FileNotFoundError('Real data not imported. Run python3 -m football ingest first.')
    return json.loads(p.read_text())

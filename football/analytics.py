"""Explicit event metrics, explainable retrieval and evidence-linked narratives."""
import math
from collections import Counter, defaultdict

FEATURES = ['passes_p90', 'progressive_p90', 'carries_p90', 'pressures_p90', 'recoveries_p90', 'shots_p90', 'xg_p90']
PROFILES = {'Progressor': [1,3,2,0,0,0,0], 'Ball winner': [0,0,0,2,3,0,0], 'Goal threat': [0,0,1,0,0,2,3], 'Balanced': [1,1,1,1,1,1,1]}

def progressive(e):
    return e['type'] == 'Pass' and e['complete'] and bool(e['location'] and e['end']) and e['end'][0] - e['location'][0] >= 15

def players(ds):
    rows = {}
    for m in ds['matches']:
        for p in m['players']:
            if p['id'] not in rows:
                rows[p['id']] = dict(p, minutes=0, matches=0, passes=0, completed=0, progressive=0, carries=0, pressures=0, recoveries=0, shots=0, xg=0, xg_observed=0, goals=0, evidence=[], teams=[])
            r = rows[p['id']]
            r['minutes'] += p['minutes']; r['matches'] += 1
            if p['team'] not in r['teams']: r['teams'].append(p['team'])
        for e in m['events']:
            r = rows.get(e['player_id'])
            if r is None: continue
            k = {'Pass':'passes','Carry':'carries','Pressure':'pressures','Ball Recovery':'recoveries','Shot':'shots'}.get(e['type'])
            if k: r[k] += 1
            r['completed'] += int(e['complete'])
            r['progressive'] += int(progressive(e))
            if e['type'] == 'Shot':
                r['goals'] += int(e['goal'])
                if e['xg'] is not None: r['xg'] += e['xg']; r['xg_observed'] += 1
            if (progressive(e) or e['type'] == 'Shot') and len(r['evidence']) < 6:
                r['evidence'].append({'match_id': m['id'], 'event_id': e['id'], 'type': e['type'], 'minute': round(e['minute'],2), 'source': m['source']})
    for r in rows.values():
        for feature in FEATURES:
            k = feature.replace('_p90','')
            r[feature] = r[k] * 90 / r['minutes'] if r['minutes'] else 0
        r['completion'] = r['completed']/r['passes'] if r['passes'] else None
    return sorted(rows.values(), key=lambda r:r['name'])

def match_summary(m):
    teams = []
    for team in [m['home'],m['away']]:
        events = [e for e in m['events'] if e['team'] == team]
        passes = [e for e in events if e['type']=='Pass']
        shots = [e for e in events if e['type']=='Shot']
        lanes = Counter('Left' if e['location'][1]<80/3 else 'Centre' if e['location'][1]<160/3 else 'Right' for e in passes if e['location'])
        network = Counter((e['player_id'],e['recipient']) for e in passes if e['complete'] and e['recipient'])
        sequences = defaultdict(lambda: {'passes':0,'shots':0,'xg':0})
        for e in events:
            s = sequences[e['possession']]
            s['passes'] += int(e['type']=='Pass'); s['shots'] += int(e['type']=='Shot'); s['xg'] += e['xg'] or 0
        teams.append({'team':team, 'passes':len(passes), 'completed':sum(e['complete'] for e in passes),
            'progressive':sum(progressive(e) for e in passes), 'shots':len(shots), 'goals':sum(e['goal'] for e in shots),
            'xg':sum(e['xg'] or 0 for e in shots), 'xg_observed':sum(e['xg'] is not None for e in shots),
            'lanes':dict(lanes), 'network':[{'from':a,'to':b,'passes':v} for (a,b),v in network.most_common(12)],
            'dangerous_sequences':sorted([dict(s,possession=k) for k,s in sequences.items() if s['shots']],key=lambda s:s['xg'],reverse=True)[:5],
            'shot_map':[{'x':e['location'][0],'y':e['location'][1], 'xg':e['xg'], 'goal':e['goal'],'player':e['player'],'minute':e['minute'],'id':e['id']} for e in shots if e['location']],
            'timeline':[{'minute':e['minute'],'xg':e['xg'] or 0} for e in shots]})
    claims = [{'text':f'{t["team"]} recorded {t["shots"]} shots and {t["progressive"]} completed forward passes of at least 15 pitch units.',
        'evidence': {'match_id':m['id'],'team':t['team'],'metrics':['shots','progressive'],'source':m['source']}} for t in teams]
    return {'id':m['id'],'date':m['date'],'home':m['home'],'away':m['away'],'teams':teams,'claims':claims,'source':m['source']}

def standardized(rows):
    means = [sum(r[k] for r in rows)/len(rows) for k in FEATURES]
    scales = [math.sqrt(sum((r[k]-means[i])**2 for r in rows)/len(rows)) or 1 for i,k in enumerate(FEATURES)]
    return {r['id']:[(r[k]-means[i])/scales[i] for i,k in enumerate(FEATURES)] for r in rows}

def ranking(ds, target=None, profile='Balanced', min_minutes=90, position='', exclude_team=''):
    if profile not in PROFILES: raise ValueError('Unknown profile')
    all_rows = players(ds)
    cohort = [r for r in all_rows if r['minutes'] >= min_minutes and (not position or r['position']==position)]
    if not cohort: return []
    vectors = standardized(cohort)
    base = next((r for r in cohort if r['id']==target),None)
    if target and base is None: raise ValueError('Target not in eligible cohort; lower minutes or change position')
    results = []
    for r in cohort:
        if r['id']==target or exclude_team in r['teams']: continue
        v = vectors[r['id']]
        distance = math.sqrt(sum((a-b)**2 for a,b in zip(v,vectors[target]))/len(FEATURES)) if target else None
        fit = sum(a*b for a,b in zip(v,PROFILES[profile]))/sum(PROFILES[profile])
        reasons = sorted(zip(FEATURES,v),key=lambda z:z[1],reverse=True)[:3]
        results.append(dict(r, fit=fit, similarity=1/(1+distance) if distance is not None else None,
            reasons=[{'metric':k,'value':r[k],'cohort_z':z} for k,z in reasons]))
    return sorted(results,key=lambda r:r['similarity'] if target else r['fit'],reverse=True)

def report(ds, pid):
    r = next((p for p in players(ds) if p['id']==pid), None)
    if r is None: raise KeyError('Player not found')
    facts = [('sample',f'{r["name"]} has {r["minutes"]:.1f} recorded minutes across {r["matches"]} matches in this dataset.', ['minutes','matches']),
        ('progression',f'{r["progressive"]} completed passes advanced the ball at least 15 pitch units ({r["progressive_p90"]:.2f} per 90).',['progressive','progressive_p90']),
        ('shooting',f'{r["shots"]} shots produced {r["goals"]} recorded shot goals. Summed xG is {r["xg"]:.2f}, available for {r["xg_observed"]} shots.', ['shots','goals','xg','xg_observed'])]
    if r['completion'] is not None: facts.append(('passing',f'Completed {r["completed"]} of {r["passes"]} attempted passes ({r["completion"]:.1%}).',['completed','passes','completion']))
    return {'player':r,'dataset':ds['kind'],'title':f'Scouting evidence · {r["name"]}', 'method':'Deterministic grounded narrative baseline; no LLM or external claims.',
        'claims':[{'id':key,'text':text,'evidence':{k:r[k] for k in keys}} for key,text,keys in facts],
        'events':r['evidence'], 'source_scope':[{'match_id':m['id'],'source':m['source']} for m in ds['matches'] if any(p['id']==pid for p in m['players'])], 'revision':ds['revision'], 'limitations':['Small historical sample; not an estimate of future performance.','Per-90 rates are not adjusted for league, opponent, team possession or role changes.','Event data does not establish off-ball positioning, character, injuries, transfer fee or availability.','Synthetic examples are not real scouting evidence.' if ds['kind']=='demo' else 'StatsBomb public coverage is selective; all conclusions are restricted to imported matches.']}

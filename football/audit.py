"""Reproducible quality report; failures are explicit, never imputed."""
from collections import Counter
import math

def audit(ds):
    errors=[]; warnings=[]; total=0; shots=0; missing_xg=0; missing_locations=0; orphan_events=0
    match_ids=set()
    for m in ds['matches']:
        if m['id'] in match_ids:errors.append(f'Duplicate match {m["id"]}')
        match_ids.add(m['id'])
        player_ids={p['id'] for p in m['players']}
        for p in m['players']:
            if not math.isfinite(p['minutes']) or p['minutes']<=0:errors.append(f'Invalid minutes: {p["id"]}')
        seen=set()
        for e in m['events']:
            total+=1
            if e['id'] in seen:errors.append(f'Duplicate event {e["id"]}')
            seen.add(e['id'])
            if e['player_id'] and e['player_id'] not in player_ids:orphan_events+=1
            if e['type']=='Shot':
                shots+=1;missing_xg+=int(e['xg'] is None);missing_locations+=int(not e['location'])
                if e['xg'] is not None and (not math.isfinite(e['xg']) or not 0<=e['xg']<=1):errors.append(f'Invalid xG {e["id"]}')
    if orphan_events:warnings.append(f'{orphan_events} player events lack lineup exposure and are excluded from player aggregates.')
    if missing_xg:warnings.append(f'{missing_xg} shots lack provider xG.')
    if len(match_ids)<20:warnings.append('Fewer than 20 matches: small research sample.')
    return {'dataset':ds['kind'],'revision':ds['revision'],'matches':len(match_ids),'events':total,'shots':shots,
        'shots_missing_xg':missing_xg,'shots_missing_location':missing_locations,'orphan_player_events':orphan_events,
        'errors':errors,'warnings':warnings,'passed':not errors}

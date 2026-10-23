"""Current Premier League player records from the public FPL feed."""
import math
from .providers import Client, SOURCES


def number(value):
    try:
        n=float(value)
        return n if math.isfinite(n) else None
    except (TypeError,ValueError):return None


class ScoutService:
    def __init__(self,client=None):self.client=client or Client()

    def players(self):
        raw,meta=self.client.fetch('fpl','bootstrap-static/',ttl=300)
        teams={t['id']:t['name'] for t in raw.get('teams',[]) if t.get('id') is not None}
        positions={p['id']:p['singular_name'] for p in raw.get('element_types',[]) if p.get('id') is not None}
        rows=[]
        for p in raw.get('elements',[]):
            minutes=number(p.get('minutes')) or 0
            totals={
                'goals':number(p.get('goals_scored')),'assists':number(p.get('assists')),
                'xg':number(p.get('expected_goals')),'xa':number(p.get('expected_assists')),
                'xgi':number(p.get('expected_goal_involvements')),'points':number(p.get('total_points')),
                'creativity':number(p.get('creativity')),'threat':number(p.get('threat')),'influence':number(p.get('influence'))
            }
            rates={k:(v*90/minutes if v is not None and minutes>0 else None) for k,v in totals.items()}
            rows.append({'id':str(p['id']),'name':(' '.join(x for x in (p.get('first_name'),p.get('second_name')) if x).strip() or p.get('web_name') or 'Unknown'),
                'short_name':p.get('web_name'),'team':teams.get(p.get('team'),'Unknown'),'position':positions.get(p.get('element_type'),'Unknown'),
                'minutes':int(minutes),'starts':p.get('starts'),'status':p.get('status'),'news':p.get('news') or '',
                'price':(number(p.get('now_cost')) or 0)/10,'form':number(p.get('form')),'points_per_game':number(p.get('points_per_game')),
                'selected_by_percent':number(p.get('selected_by_percent')),'totals':totals,'rates':rates})
        return {'data':rows,'provider':'fpl','provider_name':SOURCES['fpl']['name'],'fetched_at':meta['fetched_at'],'stale':meta['stale'],'sources':[meta],
            'coverage':'Current Fantasy Premier League player records for the English Premier League.','limitations':SOURCES['fpl']['limitations']}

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
                'creativity':number(p.get('creativity')),'threat':number(p.get('threat')),'influence':number(p.get('influence')),
                'defensive':number(p.get('defensive_contribution')),'cbi':number(p.get('clearances_blocks_interceptions')),
                'recoveries':number(p.get('recoveries')),'tackles':number(p.get('tackles')),
                'clean_sheets':number(p.get('clean_sheets')),'goals_conceded':number(p.get('goals_conceded')),
                'xgc':number(p.get('expected_goals_conceded')),'saves':number(p.get('saves')),
                'bonus':number(p.get('bonus')),'bps':number(p.get('bps')),
                'yellow_cards':number(p.get('yellow_cards')),'red_cards':number(p.get('red_cards'))
            }
            rates={k:(v*90/minutes if v is not None and minutes>0 else None) for k,v in totals.items()}
            def order(field):
                value=number(p.get(field))
                return int(value) if value is not None and value>=1 else None
            rows.append({'id':str(p['id']),'name':(' '.join(str(x) for x in (p.get('first_name'),p.get('second_name')) if x).strip() or str(p.get('web_name') or 'Unknown')),
                'short_name':p.get('web_name'),'team':teams.get(p.get('team'),'Unknown'),'position':positions.get(p.get('element_type'),'Unknown'),
                'minutes':int(minutes),'starts':p.get('starts'),'status':p.get('status'),'news':p.get('news') or '',
                'birth_date':p.get('birth_date'),'squad_number':p.get('squad_number'),
                'chance_this_round':number(p.get('chance_of_playing_this_round')),'chance_next_round':number(p.get('chance_of_playing_next_round')),
                'price':(number(p.get('now_cost')) or 0)/10,'form':number(p.get('form')),'points_per_game':number(p.get('points_per_game')),
                'selected_by_percent':number(p.get('selected_by_percent')),
                'set_pieces':{'penalties':order('penalties_order'),'direct_free_kicks':order('direct_freekicks_order'),'corners_indirect':order('corners_and_indirect_freekicks_order')},
                'totals':totals,'rates':rates})
        return {'data':rows,'provider':'fpl','provider_name':SOURCES['fpl']['name'],'fetched_at':meta['fetched_at'],'stale':meta['stale'],'sources':[meta],
            'coverage':'Current Fantasy Premier League player records for the English Premier League.','limitations':SOURCES['fpl']['limitations']}

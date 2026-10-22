"""승인된 공통 전력화 추정. 인구·점령시설 자동 가산 없음."""
from fractions import Fraction

def estimate(state,country):
    rule=state['rules']['mobilization_capacity']
    scores=state['national'] if country=='대한제국' else next(x['scores'] for x in state['foreign'] if x['country']==country)
    lost=[Fraction(0),Fraction(0)]
    if country=='중화민국':
        project=next(p for p in state['projects'] if p.get('fronts'))
        progress={f['id']:len(f['completed_stages']) for f in project['fronts']}
        progress.update({f['id']:f['completed_stages'] for f in state['japan_fronts']['fronts']})
        controlled={key:set(range(1,count+1)) for key,count in progress.items()}
        for front in project['fronts']:
            link=front.get('basis_progress_link')
            if link and front['completed_stages']:
                controlled.setdefault(link['front_id'],set()).update(range(1,link['offset']+len(front['completed_stages'])+1))
            for n in front['completed_stages']:
                for link in front.get('basis_stage_links',{}).get(str(n),[]):
                    controlled.setdefault(link['front_id'],set()).add(link['stage'])
        for front,rows in rule['china_stage_weights'].items():
            for n,row in enumerate(rows,1):
                if n in controlled.get(front,set()):
                    lost[0]+=Fraction(str(row['training']));lost[1]+=Fraction(str(row['equipment']))
    rates=[1-x/100 for x in lost]
    training=Fraction(rule['base']*scores['육군'],rule['score_base'])*rates[0]
    equipment=Fraction(rule['base']*scores['산업·상업']*scores['기술'],rule['score_base']**2)*rates[1]
    return dict(country=country,training_rate=float(rates[0]*100),equipment_rate=float(rates[1]*100),training=float(training),equipment=float(equipment),trained=int(min(training,equipment)//100*100))

def refresh(state):
    if 'mobilization_capacity' not in state['rules']:return
    state['mobilization_estimates']={'turn':state['period']['turn'],'countries':[estimate(state,c) for c in ('대한제국','중화민국','일본')]}

def report(state):
    if 'mobilization_capacity' not in state['rules']:return ''
    from 출력틀 import fill
    rows=[estimate(state,c) for c in ('대한제국','중화민국','일본')]
    return fill('war_mobilization',rows='\n'.join('| '+ ' | '.join(str(r[k]) for k in ('country','training_rate','equipment_rate','training','equipment','trained'))+' |' for r in rows))+'\n\n'+front_arrivals_report(state)


def front_arrivals_report(state):
    from 출력틀 import fill
    from 전시인력 import current
    from 전쟁계획 import front_view
    rows=[];turn=state['period']['turn']
    for p in state['projects']:
        if not p.get('manpower') or not p.get('fronts'):continue
        active=[f for f in p['fronts'] if len(f['completed_stages'])<len(f['stages'])]
        for side,country in [('player','대한제국'),('enemy',p.get('enemy_country',p['enemy']))]:
            country_data=p['manpower']['countries'][side]
            history=next((h for h in p['manpower']['history'] if h['turn']==turn and h['side']==side),{})
            next_trained=min(estimate(state,country)['trained'],sum(x['count'] for x in country_data['recruits'] if x['due']<=turn+1))
            for f in p['fronts']:
                info=history.get('front_arrivals',{}).get(f['id'])
                total=f['manpower'][side];done=len(f['completed_stages'])
                engaged=current(front_view(p,f['id']),f['stages'][done],side) if done<len(f['stages']) else 0
                recovery=sum(x['count'] for x in country_data['recoveries'] if x['front']==f['id'] and x['due']<=turn+1)
                forecast=next_trained//len(active) if f in active else 0
                cells=[turn,f['label'],country,info['new'] if info else '미기록',info['recovery'] if info else '미기록',total,total-engaged,engaged,forecast,recovery]
                rows.append('| '+' | '.join(str(x) for x in cells)+' |')
    return fill('war_front_arrivals',rows='\n'.join(rows)) if rows else ''

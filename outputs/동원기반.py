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
        for front,rows in rule['china_stage_weights'].items():
            for row in rows[:progress[front]]:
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
    return fill('war_mobilization',rows='\n'.join('| '+ ' | '.join(str(r[k]) for k in ('country','training_rate','equipment_rate','training','equipment','trained'))+' |' for r in rows))

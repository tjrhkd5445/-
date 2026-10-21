"""전선별 장비 풀의 고유 장비 추적. 단계표 반복 표기로 인한 복제 방지."""
import copy

def defender(project):
    return 'enemy' if project.get('attacker_side','player')=='player' else 'player'

def initialize(state,project):
    rule=state['rules'].get('war_equipment_regrouping')
    if not rule or state['period']['turn']<rule['effective_from_turn']:
        return
    for front in project.get('fronts',[]):
        if 'equipment_deployment' in front:continue
        side=defender(project)
        pool=project['equipment_pools'][side]['fronts'][front['id']]
        units={}
        for key,count in [('tanks',pool['tanks'])]+[(f'{category}:{kind}',n) for category in ('ships','aircraft') for kind,n in pool[category].items()]:
            units[key]=[{'id':f'{front["id"]}:{key}:{i}','status':'available','from_stage':len(front['completed_stages'])+1,'from_turn':state['period']['turn']} for i in range(count)]
        front['equipment_deployment']={'initialized_turn':state['period']['turn'],'units':units,'history':[]}

def eligible(project,stage,key):
    if key=='tanks':return '육군' in stage['military_fields']
    if key.startswith('ships:'):return '해군' in stage['military_fields']
    mission={'전투기':'fighter','폭격기':'bomber'}[key.split(':',1)[1]]
    side=defender(project)
    return '공군' in stage['military_fields'] and any(b['side']==side and b.get('operational',True) and b['available_from_stage']<=stage['number']<=b.get('available_through_stage',len(project['stages'])) and mission in b.get('supported_types',['fighter','bomber']) for b in project.get('airfields',[]) if b['id'] in stage.get('air_operations',{}).get(side,{}).get('base_ids',[]))

def selected(project,stage,key,turn):
    category,_,kind=key.partition(':');force=stage['forces'][defender(project)]
    baseline=force.get(category,0) if category=='tanks' else force.get(category,{}).get(kind,0)
    units=project['equipment_deployment']['units'][key]
    ready=[u for u in units if u['status']=='available' and u['from_turn']<=turn and u['from_stage']<=stage['number']]
    # 재합류분은 기존 단계 배치에 추가. 미투입 예비는 원래 배치 한도 내에서만 사용.
    survivors=[u for u in ready if u.get('regrouped')]
    ordinary=[u for u in ready if not u.get('regrouped')]
    return ordinary[:baseline]+survivors if eligible(project,stage,key) else []

def current_stage(state,project,stage):
    if 'equipment_deployment' not in project:return stage
    result=copy.deepcopy(stage);force=result['forces'][defender(project)]
    for key in project['equipment_deployment']['units']:
        category,_,kind=key.partition(':')
        count=len(selected(project,stage,key,state['period']['turn']))
        if category=='tanks':force['tanks']=count
        else:force[category][kind]=count
    # 기종별 총수도 축소된 배치와 일치시킨다.
    for mission,label in [('fighter','전투기'),('bomber','폭격기')]:
        remaining=force['aircraft'].get(label,0)
        if mission in force.get('aircraft_models',{}):
            for model,n in force['aircraft_models'][mission].items():
                force['aircraft_models'][mission][model]=min(n,remaining);remaining-=min(n,remaining)
    return result

def redistribute(state,project,before,after):
    if 'equipment_deployment' not in project:return
    if after<before:
        for units in project['equipment_deployment']['units'].values():
            for u in units:
                if u['status']=='available' and u['from_stage']<=before+1:
                    u['from_stage']=min(u['from_stage'],after+1)
        return
    if after==before:return
    data=project['equipment_deployment'];turn=state['period']['turn']
    if any(r['turn']==turn for r in data['history']):raise ValueError('장비 재합류 동일 턴 중복 처리')
    changes={}
    for key,units in data['units'].items():
        affected={u['id'] for stage in project['stages'][before:after] for u in selected(project,stage,key,turn)}
        defeated=[u for u in units if u['id'] in affected]
        count=len(defeated)*3//10
        destination=next((st['number'] for st in project['stages'][after:] if eligible(project,st,key)),None)
        for i,u in enumerate(defeated):
            u['status']='available' if i<count and destination is not None else 'reserve' if i<count else 'unavailable'
            u.update(from_turn=turn+1,from_stage=destination or len(project['stages'])+1,regrouped=True)
        changes[key]={'engaged':len(defeated),'regrouped':count,'unavailable':len(defeated)-count,'destination_stage':destination}
    data['history'].append({'turn':turn,'before':before,'after':after,'changes':changes})

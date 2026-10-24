"""현재 단계의 공개 전력·지형·비행장으로 작전 보정만 계산한다."""
from 판정지원 import tier

MILITARY=('육군','해군','공군')

def stage_context(state,event,choice=None):
    ident=(choice or {}).get('effect_plan',{}).get('war_project_id') or event.get('war_project_id')
    project=next((p for p in state['projects'] if p['id']==ident and p['project_type']=='war_campaign'),None)
    if not project or project['status']!='진행 중':raise ValueError('진행 중인 전쟁프로젝트 필요')
    if project.get('fronts'):
        from 전쟁계획 import front_view
        project=front_view(project,event.get('front_id'))
    number=len(project['completed_stages'])+1
    if event.get('stage_number')!=number:raise ValueError('현재 단계와 공개 사건 단계가 다릅니다')
    from 장비재합류 import current_stage
    return project,current_stage(state,project,project['stages'][number-1])

def validate_stage(stage):
    fields=stage.get('military_fields')
    if not isinstance(fields,list) or not fields or len(set(fields))!=len(fields) or any(f not in MILITARY for f in fields):raise ValueError('단계별 육해공 적용 군종 사전 고정 필요')
    terrain=stage.get('terrain',{})
    if not terrain.get('description') or type(terrain.get('attacker_modifier')) is not int or not -3<=terrain['attacker_modifier']<=0:raise ValueError('단일 대표 지형 설명·공격자 보정0~-3 필요')
    if not stage.get('terrain',{}).get('kind'):raise ValueError('대표 지형 유형 필요')
    for side in ('player','enemy'):
        force=stage.get('forces',{}).get(side,{})
        if type(force.get('personnel')) is not int or force['personnel']<0:raise ValueError('양측 단계별 투입 인원 필요')
        if type(force.get('divisions')) is not int or force['divisions']<0:raise ValueError('양측 단계별 투입 사단 수 필요')
        for key in ('ships','aircraft'):
            if not isinstance(force.get(key),dict) or any(type(v) is not int or v<0 for v in force[key].values()):raise ValueError('단계별 함종·기종 수량 필요')
    if '육군' in fields and any(stage['forces'][side]['personnel']==0 for side in ('player','enemy')):raise ValueError('육상전 병력비 계산에 양측 투입 인원 필요')
    if '공군' in fields:
        for side in ('player','enemy'):
            air=stage.get('air_operations',{}).get(side,{})
            if air.get('mission') not in ('fighter','bomber') or not isinstance(air.get('base_ids'),list):raise ValueError('항공 임무와 사용할 공개 비행장 목록 필요')

def validate_project(project):
    if project.get('equipment_rule_version')==1 and (project.get('fronts') or not project.get('equipment_pools')):
        from 장비전력 import validate_equipment_project
        validate_equipment_project(project)
    if project.get('fronts'):
        from 전쟁계획 import front_view
        ids=[f.get('id') for f in project['fronts']]
        if any(not x for x in ids) or len(ids)!=len(set(ids)):raise ValueError('전선 식별자 중복/누락')
        for ident in ids:validate_project(front_view(project,ident))
        return
    bases=project.get('airfields',[])
    if not isinstance(bases,list):raise ValueError('공개 비행장 목록 필요')
    ids=set()
    for b in bases:
        if not b.get('id') or b['id'] in ids or not b.get('name') or b.get('side') not in ('player','enemy'):raise ValueError('비행장 식별/소유측 오류')
        ids.add(b['id'])
        if type(b.get('available_from_stage')) is not int or not 1<=b['available_from_stage']<=len(project['stages'])+1:raise ValueError('비행장 사용 가능 단계 오류')
        if b.get('available_through_stage') is not None and (type(b['available_through_stage']) is not int or b['available_through_stage']<b['available_from_stage'] or b['available_through_stage']>len(project['stages'])):raise ValueError('비행장 사용 종료 단계 오류')
        if not isinstance(b.get('distance_km_by_stage'),dict):raise ValueError('비행장별 단계 목표까지의 계획거리 필요')
        if any(not isinstance(v,(int,float)) or isinstance(v,bool) or v<0 for v in b['distance_km_by_stage'].values()):raise ValueError('비행장 거리 오류')
        if b['side']=='enemy' and not isinstance(b.get('radius_km'),dict):raise ValueError('적 항공기 작전반경 사전 추정 필요')
    for stage in project['stages']:
        validate_stage(stage)
        for side,air in stage.get('air_operations',{}).items():
            for ident in air['base_ids']:
                base=next((b for b in bases if b['id']==ident and b['side']==side),None)
                if not base or str(stage['number']) not in base['distance_km_by_stage']:raise ValueError('단계별 항공지원 비행장/거리 미공개')

def _air_profile_available(state,project,stage,side):
    air=stage.get('air_operations',{}).get(side,{})
    mission=air.get('mission');number=stage['number']
    if not mission:return False
    # 출격 가능 여부를 먼저 확인한다. 장비 수량비는 장비전력.py에서 별도로 계산한다.
    label={'fighter':'전투기','bomber':'폭격기'}[mission]
    if stage['forces'][side]['aircraft'].get(label,0)<=0:return False
    for b in project.get('airfields',[]):
        if b['id'] not in air.get('base_ids',[]) or b['side']!=side or b['available_from_stage']>number or number>b.get('available_through_stage',len(project['stages'])):continue
        if not b.get('operational',True) or mission not in b.get('supported_types',['fighter','bomber']):continue
        if side=='player':
            model=air.get('model','new' if state['aircraft_operations'].get('new_targets_active') else 'legacy');models=state['aircraft_operations'].get('models',{}).get(mission)
            if models is not None:
                if model not in models:raise ValueError('배치 항공기 구형/신형 프로필 미등록')
                if models[model]['count']<=0:return False
                radius=models[model]['radius_km']
            else:radius=state['aircraft_operations'].get('current_'+mission+'_radius_km')
        else:radius=b.get('radius_km',{}).get(mission)
        distance=b['distance_km_by_stage'].get(str(number))
        if radius is None or distance is None:raise ValueError('기체 작전반경/목표 거리 미확인')
        if distance<=radius:return True
    return False

def available_aircraft(state,project,stage,side):
    """혼성 배치의 기종별 반경을 따로 확인해 실제 지원 가능 수량만 반환한다."""
    air=stage.get('air_operations',{}).get(side,{})
    mission=air.get('mission')
    if not mission:return 0
    label={'fighter':'전투기','bomber':'폭격기'}[mission]
    force=stage['forces'][side];count=force['aircraft'].get(label,0)
    models=force.get('aircraft_models',{}).get(mission) if side=='player' else None
    if models is None:return count if _air_profile_available(state,project,stage,side) else 0
    if any(type(v) is not int or v<0 for v in models.values()) or sum(models.values())!=count:raise ValueError('기종별 배치 합계 불일치')
    total=0
    import copy
    for model,number in models.items():
        if not number:continue
        profile=state['aircraft_operations']['models'][mission].get(model)
        if profile is None or number>profile['count']:raise ValueError('보유 기종 수량 초과')
        test=copy.deepcopy(stage);test['air_operations'][side]['model']=model;test['forces'][side]['aircraft'][label]=number
        if _air_profile_available(state,project,test,side):total+=number
    return total


def air_available(state,project,stage,side):
    from fractions import Fraction
    from 장비전력 import difference_rule,mission_aircraft
    if difference_rule(state):
        rate=Fraction(str(stage['forces'][side].get('equipment_readiness',{}).get('aircraft',1)))
        return any(int(mission_aircraft(state,project,stage,side,mission)*rate)>0 for mission in ('fighter','bomber'))
    count=available_aircraft(state,project,stage,side)
    rate=stage['forces'][side].get('equipment_readiness',{}).get('aircraft',1)
    return int(count*Fraction(str(rate)))>0


def personnel_modifier(attacker,defender):
    from fractions import Fraction
    if attacker==0 and defender==0:return 0
    if defender==0:return 3
    if attacker==0:return -3
    ratio=Fraction(attacker,defender)
    for boundary,value in [(Fraction(1,2),-3),(Fraction(2,3),-2),(Fraction(4,5),-1),(Fraction(5,4),0),(Fraction(3,2),1),(Fraction(2),2)]:
        if ratio<boundary:return value
    return 3

def calculate(state,event,choice=None):
    project,stage=stage_context(state,event,choice);validate_stage(stage)
    side=project.get('attacker_side','player');defender='enemy' if side=='player' else 'player'
    enemy=next((f['scores'] for f in state['foreign'] if f['country']==project.get('enemy_country',project['enemy'])),None)
    if enemy is None:enemy=project.get('enemy_national_scores')
    if enemy is None:raise ValueError('적 군종 국정점수 추정 등록 필요')
    scores={'player':state['national'],'enemy':enemy};available={s:air_available(state,project,stage,s) for s in ('player','enemy')} if '공군' in stage['military_fields'] else {}
    quality_rule=state['rules'].get('war_operational_quality_sum',{})
    use_sum=bool(quality_rule) and state['period']['turn']>=quality_rule['effective_from_turn']
    fields=[f for f in stage['military_fields'] if f!='공군' or any(available.values())]
    if use_sum:
        fields=[f for f in fields if f!='해군' or any(
            int(n*stage['forces'][s]['equipment_readiness']['ships'])>0
            for s in ('player','enemy') for n in stage['forces'][s]['ships'].values())]
    gaps={}
    for f in fields:
        a=0 if f=='공군' and not available[side] else tier(scores[side][f])
        d=0 if f=='공군' and not available[defender] else tier(scores[defender][f])
        gaps[f]=a-d
    equipment=sum(gaps.values())/len(gaps) if gaps else 0
    if use_sum:
        cap=quality_rule['total_cap']
        equipment=max(-cap,min(cap,sum(gaps.values())))
    from 방어병력 import current_personnel
    personnel=personnel_modifier(current_personnel(project,stage,side),current_personnel(project,stage,defender)) if '육군' in stage['military_fields'] else 0
    terrain=stage['terrain']['attacker_modifier']
    gear={'total':0,'modifiers':{},'powers':{},'active_domains':[]}
    if project.get('equipment_rule_version')==1:
        from 장비전력 import equipment_modifier
        gear=equipment_modifier(state,project,stage,side,defender)
    return {'applied_to':side,'stage_number':stage['number'],'personnel':personnel,'equipment':equipment,'terrain':terrain,'total':personnel+equipment+terrain+gear['total'],'operational_quality':equipment,'equipment_ratio':gear['total'],'equipment_details':gear,'military_fields':fields,'military_gaps':gaps,'air_available':available}

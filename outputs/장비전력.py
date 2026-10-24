"""사전 공개 배치·가동률·기지 조건으로 장비 전력비만 계산한다."""
from fractions import Fraction
from math import floor

def difference_rule(state):
    rule=state['rules'].get('war_equipment_difference')
    return rule if rule and state['period']['turn']>=rule['effective_from_turn'] else None

def mission_aircraft(state,project,stage,side,mission):
    import copy
    from 작전보정 import available_aircraft
    test=copy.deepcopy(stage)
    test['air_operations'][side]['mission']=mission
    test['air_operations'][side].pop('model',None)
    return available_aircraft(state,project,test,side)

def ratio_modifier(ours,theirs):
    from 작전보정 import personnel_modifier
    return personnel_modifier(ours,theirs)

def effective_equipment(state,project,stage,side):
    from 작전보정 import available_aircraft
    rules=state['rules']['war_equipment_ratio'];force=stage['forces'][side]
    rates=force.get('equipment_readiness')
    if not isinstance(rates,dict):raise ValueError('양측 장비 가동률 사전 공개 필요')
    for key in ('tanks','ships','aircraft'):
        value=rates.get(key)
        if isinstance(value,bool) or not isinstance(value,(int,float)) or not 0<=value<=1:raise ValueError('장비 가동률은0~1')
    for key in ('tank_model_coefficient','aircraft_model_coefficient'):
        v=force.get(key)
        if isinstance(v,bool) or not isinstance(v,(int,float)) or v<=0:raise ValueError('양측 기종계수 공개 필요')
    def ready(n,key):
        if type(n) is not int or n<0:raise ValueError('장비 수량은0이상 정수')
        return floor(Fraction(n)*Fraction(str(rates[key])))
    result={}
    if '육군' in stage['military_fields']:
        if 'tanks' not in force:raise ValueError('단계별 전차 수량 공개 필요')
        terrain=stage['terrain'].get('tank_factor')
        if terrain not in (0,0.25,0.5,0.75,1):raise ValueError('전차 지형계수 공개 필요')
        result['전차']=ready(force['tanks'],'tanks')*Fraction(str(force.get('tank_model_coefficient',1)))*Fraction(str(terrain))
    if '해군' in stage['military_fields']:
        weights=rules['ship_weights'];total=Fraction(0)
        for kind,n in force['ships'].items():
            if kind not in weights:raise ValueError('함종 가중치 미등록: '+kind)
            total+=ready(n,'ships')*Fraction(str(weights[kind]))
        result['해군']=total
    if '공군' in stage['military_fields']:
        if difference_rule(state):
            for mission,label in [('fighter','전투기'),('bomber','폭격기')]:
                result[label]=ready(mission_aircraft(state,project,stage,side,mission),'aircraft')*Fraction(str(force['aircraft_model_coefficient']))
            return result
        mission=stage['air_operations'][side]['mission'];label={'fighter':'전투기','bomber':'폭격기'}[mission]
        # 서로 다른 임무 전력을 하나의 비율로 비교하지 않는다.
        if mission!=stage['air_operations']['enemy' if side=='player' else 'player']['mission']:raise ValueError('공군 장비 비교는 양측 동일 임무 필요')
        result['공군']=ready(available_aircraft(state,project,stage,side),'aircraft')*Fraction(str(force.get('aircraft_model_coefficient',1)))
    return result

def equipment_modifier(state,project,stage,attacker,defender):
    powers={side:effective_equipment(state,project,stage,side) for side in ('player','enemy')}
    rule=difference_rule(state)
    if rule:
        parts={}
        cap=Fraction(str(rule['component_cap']))
        for key in powers[attacker]:
            gap=powers[attacker][key]-powers[defender][key]
            parts[key]=max(-cap,min(cap,gap/Fraction(str(rule['point_thresholds'][key]))))
        modifiers={key:value for key,value in parts.items() if key not in ('전투기','폭격기')}
        if '공군' in stage['military_fields']:
            modifiers['공군']=(parts['전투기']+parts['폭격기'])/2
        subtotal=sum(modifiers.values(),Fraction(0))
        total=int(max(-rule['total_cap'],min(rule['total_cap'],subtotal)))
        return {'total':total,'modifiers':{k:float(v) for k,v in modifiers.items()},'component_modifiers':{k:float(v) for k,v in parts.items()},'unrounded_total':float(subtotal),'powers':{s:{k:float(v) for k,v in values.items()} for s,values in powers.items()},'active_domains':[k for k in modifiers if k!='공군' and (powers[attacker][k] or powers[defender][k])]+(['공군'] if any(powers[s].get(k,0) for s in powers for k in ('전투기','폭격기')) else [])}
    active=[key for key in powers[attacker] if powers[attacker][key] or powers[defender][key]]
    modifiers={key:ratio_modifier(powers[attacker][key],powers[defender][key]) for key in active}
    return {'total':sum(modifiers.values())/len(modifiers) if modifiers else 0,'modifiers':modifiers,'powers':{side:{key:float(v) for key,v in values.items()} for side,values in powers.items()},'active_domains':active}

def validate_equipment_project(project):
    """배치 풀과 동시에 사용 가능한 양 전선 장비를 대조한다."""
    if project.get('status')=='진행 중' and any(f.get('redeployed_to') for f in project.get('fronts',[])):raise ValueError('이관 완료 전선을 새 배속 검증 없이 재활성화할 수 없음')
    views=project.get('fronts') or [project]
    if project.get('fronts') and not project.get('equipment_pools'):raise ValueError('두 전선 장비 배분 풀 필요')
    pools=project.get('equipment_pools',{})
    for front in views:
        for stage in front['stages']:
            factor=stage['terrain'].get('tank_factor')
            if factor not in (0,0.25,0.5,0.75,1):raise ValueError('전차 지형계수 필요')
            for side in ('player','enemy'):
                f=stage['forces'][side]
                if type(f.get('tanks')) is not int or f['tanks']<0:raise ValueError('전차 수량 필요')
                rates=f.get('equipment_readiness',{})
                for key in ('tanks','ships','aircraft'):
                    v=rates.get(key)
                    if isinstance(v,bool) or not isinstance(v,(int,float)) or not 0<=v<=1:raise ValueError('양측 가동률 필요')
                for key in ('tank_model_coefficient','aircraft_model_coefficient'):
                    v=f.get(key)
                    if isinstance(v,bool) or not isinstance(v,(int,float)) or v<=0:raise ValueError('양측 기종계수 필요')
                for kind in f['ships']:
                    if kind not in ('전함','장갑순양함','순양함','구축함','경비정'):raise ValueError('미등록 함종')
                models=f.get('aircraft_models',{})
                for mission,label in [('fighter','전투기'),('bomber','폭격기')]:
                    if mission in models and (any(type(v) is not int or v<0 for v in models[mission].values()) or sum(models[mission].values())!=f['aircraft'].get(label,0)):raise ValueError('기종별 단계 배치 합계 불일치')
                if pools and not front.get('redeployed_to') and stage['number']>len(front.get('completed_stages',[])):
                    pool=pools[side]['fronts'][front['id']]
                    if f['tanks']>pool['tanks']:raise ValueError('전선 전차 배분 초과')
                    for mission,counts in models.items():
                        if any(n>pool.get('aircraft_models',{}).get(mission,{}).get(model,0) for model,n in counts.items()):raise ValueError('전선 기종별 배분 초과')
                    for category in ('ships','aircraft'):
                        if any(n>pool[category].get(k,0) for k,n in f[category].items()):raise ValueError('전선 장비 배분 초과')
    for side,data in pools.items():
        fs=list(data['fronts'].values());stock=data['available_stock']
        if sum(f['tanks'] for f in fs)>stock['tanks']:raise ValueError('전차 중복배분')
        for category in ('ships','aircraft'):
            for kind in set(k for f in fs for k in f[category]):
                if sum(f[category].get(kind,0) for f in fs)>stock[category].get(kind,0):raise ValueError('양 전선 장비 중복배분')

        for mission in stock.get('aircraft_models',{}):
            for model,number in stock['aircraft_models'][mission].items():
                if sum(f.get('aircraft_models',{}).get(mission,{}).get(model,0) for f in fs)>number:raise ValueError('양 전선 기종별 중복배분')

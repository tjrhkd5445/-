"""공개 코스트 세 종류를 기계적으로 집계. 기타 부담은 사용자 명시만 허용."""
def profile(state,event,choice):
    from 판정유형 import is_war
    if is_war(event):return None
    plan=choice['effect_plan'];targets=plan.get('targets',[])
    positives=[i for i,t in enumerate(targets) if t.get('domain','national')=='national' and t.get('success_sign',1)>0]
    primary=choice.get('primary_reward_index',positives[0] if positives else None)
    if primary is not None and primary not in positives:raise ValueError('주된 보상은 상승하는 우리 국정 대상이어야 합니다')
    main=targets[primary]['target'] if primary is not None else None
    types=[]
    cost=plan.get('project_spec',{}).get('cash',{}).get('base',0) if plan.get('stage')=='project_start' else plan.get('cash_cost',0)
    if cost>0:types.append('cash')
    country=event.get('actual_opponent',{}).get('country')
    if event['interaction_type']=='actual_opposition' and country and choice.get('stance')=='hardline':
        foreign=next(f for f in state['foreign'] if f['country']==country)
        if foreign['attitude']>0:types.append('foreign_attitude')
    if any(t.get('domain','national')=='national' and t['target']!=main and t.get('success_sign',1)<0 and state['national'][t['target']]>0 for t in targets):types.append('other_national')
    manual=choice.get('manual_burdens',[]);seen=set(types)
    for item in manual:
        if not isinstance(item,dict) or not item.get('type') or not item.get('user_instruction'):raise ValueError('기타 부담은 종류와 플레이어 직접 명시 원문 필요')
        if item['type'] in ('cash','foreign_attitude','other_national'):raise ValueError('자동 부담을 수동으로 중복 등록할 수 없음')
        if item['type'] not in seen:types.append(item['type']);seen.add(item['type'])
    return {'version':1,'types':types,'points':min(3,len(types)),'primary_reward_index':primary}

def sides(state,grade,burden):
    return state['rules']['cost_burden_rewards']['dice'][str(burden['points'])][grade]

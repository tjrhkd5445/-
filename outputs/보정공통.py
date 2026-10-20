"""확인된 기계 구간·명시 역량 연결만 처리한다."""
from 게임자료 import RecoveryRequired

OPPOSED_DIFFICULTY_ADJUSTMENTS={'매우 쉬움':2,'쉬움':1,'보통':0,'다소 어려움':-1,'어려움':-2,'매우 어려움':-3,'극한':-4}

def capacity_score(count):
    """구성 등록·삭제 때만 호출하는 승인 구간표."""
    if type(count) is not int or count < 0:raise ValueError('구성 수는 0 이상의 정수')
    if count == 0:return 0
    if count == 1:return 1
    if count <= 3:return 2
    if count <= 6:return 3
    if count <= 10:return 4
    return 5

def refresh_capacities(state):
    """전체 구성표 변경 시 중복 검증 후 저장점수를 갱신한다. 판정에서는 호출하지 않는다."""
    seen=set();updates=[]
    for item in state['explicit_bonuses']:
        if item.get('kind')=='campaign_preparation':continue
        members=item['components']
        if not isinstance(members,list):raise ValueError('역량 구성 목록 필요')
        for member in members:
            if member in seen:raise ValueError('보정치 중복 편입: '+member)
            seen.add(member)
        updates.append((item,len(members),capacity_score(len(members))))
    for item,count,bonus in updates:
        item.update(component_count=count,bonus=bonus)

def normalize_reviews(state,reviews):
    registry={x['keyword']:x for x in state['explicit_bonuses']};result=[];seen={}
    for raw in reviews:
        item=dict(raw);name=item['keyword']
        if name not in registry:raise RecoveryRequired('역량 미등록/원명칭 미복구: '+name)
        if type(item.get('apply')) is not bool or not item.get('reason'):raise ValueError('활동 유형의 적용/제외 판단 필요')
        if name in seen:
            if seen[name]!=item['apply']:raise ValueError('동일 역량의 적용 판단 충돌')
            continue
        seen[name]=item['apply'];result.append(item)
    return result

def alias_targets(state,name):
    # 원구성별 역량 연결이 복구되지 않은 동안 옛 제도명으로 임의 연결하지 않는다.
    if name in {x['keyword'] for x in state['explicit_bonuses']}:return [name]
    raise RecoveryRequired('옛 보정명→역량 연결 미복구: '+name)

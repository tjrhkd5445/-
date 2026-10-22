"""단계별 최초 배치와 재합류 병력의 중복 없는 공통 원장."""
def defending_side(project):return 'enemy' if project.get('attacker_side','player')=='player' else 'player'

def initial_personnel(project,stage):
    # 과거 단계표에 병력이 없으면 임의로 추정하지 않는다.
    return stage.get('forces',{}).get(defending_side(project),{}).get('personnel')

def deployment(project):
    if project.get('defender_deployment') is not None:return project['defender_deployment']
    initial={str(s['number']):initial_personnel(project,s) for s in project['stages']}
    if any(type(n) is not int or n<0 for n in initial.values()):raise ValueError('단계별 최초 방어 병력 필요')
    return {'remaining_by_stage':initial,'reinforcements_by_stage':{k:0 for k in initial},'initial_total':sum(initial.values()),'unavailable_personnel':0,'peace_remaining_personnel':0}

def current_personnel(project,stage,side):
    from 전시인력 import current
    value=current(project,stage,side)
    if value is not None:return value
    if side!=defending_side(project):return stage['forces'][side]['personnel']
    return deployment(project)['remaining_by_stage'][str(stage['number'])]

def redistribute(project,before,after):
    """한 전투에 돌파한 모든 방어군은 한번만30% 계산. 후퇴 시 병력 복제 없음."""
    data=deployment(project);project['defender_deployment']=data
    remaining=data['remaining_by_stage'];incoming=data['reinforcements_by_stage']
    report=None
    if after>before:
        keys=[str(n) for n in range(before+1,after+1)]
        defeated=sum(remaining[k] for k in keys);regrouped=defeated*3//10
        for k in keys:remaining[k]=0;incoming[k]=0
        data['unavailable_personnel']+=defeated-regrouped
        if after<len(project['stages']):
            target=str(after+1);remaining[target]+=regrouped;incoming[target]+=regrouped
        else:data['peace_remaining_personnel']+=regrouped
        report={'defeated_personnel':defeated,'regrouped_personnel':regrouped,'unavailable_personnel':defeated-regrouped,'destination_stage':after+1 if after<len(project['stages']) else None}
    elif after<before:
        # 공격자 후퇴로 방어군이 앞으로 이동한다. 패배 부대나 최초 배치를 부활시키지 않는다.
        origin=str(before+1);target=str(after+1)
        moved=remaining[origin];remaining[origin]=0;incoming[origin]=0
        remaining[target]+=moved;incoming[target]+=moved
        report={'counteradvance_personnel':moved,'destination_stage':after+1}
    if sum(remaining.values())+data['unavailable_personnel']+data['peace_remaining_personnel']!=data['initial_total']:raise ValueError('방어 병력 보존·중복 검사 실패')
    return report

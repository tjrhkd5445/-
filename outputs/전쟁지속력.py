"""새로 선전포고한 전쟁만 분기별 공유 지속력을 차감한다."""
import copy


def declaration_policy(state):
    rule=state.get('rules',{}).get('war_endurance_clock')
    if not rule or state['period']['turn']<rule['effective_from_turn']:
        return None
    return copy.deepcopy(rule)


def initialize(project,campaign):
    policy=campaign.get('endurance_clock')
    if policy:
        project['endurance_clock']=copy.deepcopy(policy)
        project['attacker_endurance']=policy['initial_endurance']


def end_quarter(state):
    from 전쟁계획 import finish_war
    turn=state['period']['turn']
    changes=[]
    for project in state['projects']:
        policy=project.get('endurance_clock')
        if project.get('project_type')!='war_campaign' or not policy or project.get('status')!='진행 중':
            continue
        history=project.setdefault('endurance_clock_history',[])
        if any(row['turn']==turn for row in history):
            continue
        before=project['attacker_endurance']
        fronts=project.get('fronts') or [project]
        complete=all(len(f['completed_stages'])==len(f['stages']) for f in fronts)
        # 전투 패배로 0이 된 경우는 목표 완료보다 패전이 우선한다.
        if before<=0:
            finish_war(state,project,'defender','공격자 전쟁지속력 소진')
            continue
        if complete:
            finish_war(state,project,'attacker','등록된 모든 전선 필수 단계 완료')
            continue
        after=max(0,before-policy['quarterly_decay'])
        project['attacker_endurance']=after
        row={'turn':turn,'before':before,'after':after,'loss':before-after,'reason':'분기 경과 자동 감소'}
        history.append(row)
        changes.append({'war_project_id':project['id'],**row})
        if after==0:
            finish_war(state,project,'defender','분기 경과로 공격자 전쟁지속력 소진')
    return changes

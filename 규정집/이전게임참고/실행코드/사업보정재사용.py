"""장기 착수 명시목록의 저장·재사용 경계."""
import copy
from 게임자료 import digest,RecoveryRequired

def dependencies(state,project):
    names=project.get('player_named_bonuses',[])
    # 숫자/구성 수 변화는 저장된 적용 판단을 다시 추론할 이유가 아니다.
    return {'objective':project.get('objective'),'completion_condition':project.get('completion_condition'),'context_version':project.get('bonus_context_version',0),
            'capacities':[{'keyword':b['keyword'],'scope':b['scope']} for b in state['explicit_bonuses'] if b['keyword'] in names],
            'activity_rule':state['rules']['명시 보정']}

def remember(state,project,reviews):
    project['saved_bonus_assessment']=copy.deepcopy(reviews)
    project['saved_bonus_signature']=digest(dependencies(state,project))

def reuse(state,project):
    if project.get('bonus_conditions_changed'):raise RecoveryRequired('사업 조건 변경·관련 역량만 재검토 필요')
    if project.get('saved_bonus_signature')!=digest(dependencies(state,project)):raise RecoveryRequired('사업 보정 의존값 변경 또는 저장 서명 미복구')
    return copy.deepcopy(project['saved_bonus_assessment'])

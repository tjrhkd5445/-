"""구조 입력 검수. 원문 지시와 추가행동 검토를 보존한다."""
from 보정공통 import normalize_reviews

def additional_action(source):
    if not source.get('additional_command'):return None
    action=source.get('additional_action')
    if not action or not source.get('assessment'):raise ValueError('추가 명령에는 실제 권한·자원 검토 필요')
    for key in ['goal','target','means']:
        if not isinstance(action.get(key),str) or not action[key]:raise ValueError('추가행동 문자열 누락: '+key)
    for key in ['resources','constraints','checks']:
        if not isinstance(action.get(key),list):raise ValueError('추가행동 목록 누락: '+key)
    return action

def project_spec(choice):
    spec=choice.get('project_spec')
    if spec is None:return None
    for key in ['project_type','objective','completion_condition']:
        if not spec.get(key):raise ValueError('사업 공개구조 누락: '+key)
    if not spec.get('completion_base_dc') and not spec.get('completion_difficulty'):raise ValueError('완료난이도/DC 누락')
    if not choice.get('completion_effect_plan'):raise ValueError('완료효과 공개 필요')
    return spec

def prepare_input(state,payload):
    if payload.get('turn')!=state['period']['turn']:raise ValueError('턴 불일치')
    for case in payload.get('cases',[]):
        if not case.get('assessment'):raise ValueError('명령의 실제 내용·권한 검토 필요')
        normalize_reviews(state,case.get('bonus_review',[]));additional_action(case)
    if sum(bool(c.get('sovereign')) for c in payload.get('cases',[]))>1:raise ValueError('황권은 턴당1회')
    return payload

def commit_input(state,result,payload):
    if not result:raise ValueError('확정 계산 결과 필요')
    if any(not j.get('assessment') for j in payload.get('judgments',[]) if j.get('state_updates')):raise ValueError('상태변경의 실제 검토 필요')
    return payload

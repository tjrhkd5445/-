"""유형 판단의 필수 근거를 검수한다. 서술의 의미·시대 적합성은 진행자가 판단한다."""
VERSION=1


def nonempty(value):return isinstance(value,str) and bool(value.strip())


def validate_event(event):
    kind=event.get('type')
    if kind not in ('policy_competition','actual_opposition','project_start'):
        raise ValueError('사건 유형은 정책경쟁/실제대항/합의 장기착수만 지원')
    if not nonempty(event.get('type_reason')):
        raise ValueError('사건 유형 판단 근거(type_reason) 필요')
    review=event.get('stakeholder_review')
    if not isinstance(review,list):
        raise ValueError('이해관계자 검토(stakeholder_review) 목록 필요')
    for actor in review:
        if not isinstance(actor,dict) or not all(nonempty(actor.get(k)) for k in ('actor','interest','demand','action')):
            raise ValueError('이해관계자 주체·이익·요구·실제 행동을 짧게 명시해야 함')
    if kind=='project_start' and event.get('agreed_project') is not True:
        raise ValueError('장기 착수는 합의된 사업만 허용')
    if kind=='actual_opposition':
        opponent=event.get('opponent')
        if not isinstance(opponent,dict) or not all(nonempty(opponent.get(k)) for k in ('name','action','failure_effect')):
            raise ValueError('실제대항 상대·실제 행동·실패 효과 필요')
        if not any(actor['actor']==opponent['name'] for actor in review):
            raise ValueError('실제대항 상대가 이해관계자 검토에 있어야 함')
    return True

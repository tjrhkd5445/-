"""생성 테스트용 구조 입력. 전문 분야 의미 적합성은 이 fixture로 입증하지 않는다."""
def linkage_rows(slot):
    return [dict(number=n,field_id=fid,field_action=f'시험 분야 {fid}의 행동',problem_resolution=f'시험 {n}의 장애 해소',direct_effect=f'시험 {n}의 직접 성과') for n,fid in enumerate(slot['field_ids'],1)]


def approve(state,slot_id,e,api):
    module=e.dependency('사건반복검수');view=module.context(state)
    concept={'actor':'시험 담당자','issue':'시험 쟁점 '+slot_id,'obstruction':'시험 장애 '+slot_id,'resolution':'시험 해결 '+slot_id}
    payload={'slot_id':slot_id,'reference_hash':view['reference_hash'],'comparison_hash':view['comparison_hash'],
             'concept':concept,'repeated_ids':[],'distinct_reason':'다른 시험 슬롯과 독립적인 작업 검증'}
    slot=next(x for x in state['schedule'] if x['id']==slot_id)
    if module.linkage_required(slot):payload['field_linkage_reviews']=linkage_rows(slot)
    if slot.get('difficulty_review_version')==1:
        payload['challenge_review']={k:'구조 검증용 '+k for k in module.CHALLENGE_KEYS}
    return module.review(state,payload,api)


def final_linkage(event,slot,e):
    module=e.dependency('사건반복검수')
    if module.linkage_required(slot):
        for choice,row in zip(event['choices'],linkage_rows(slot)):
            choice['field_linkage_review']=dict(row,concept_review_hash=module.digest(slot['concept_review']),action_text=choice['response']['action'],speech_text=choice['speech'])

    if slot.get('difficulty_review_version')==1:
        def attach(owner,requirement,action):
            owner['difficulty_review']=dict(requirement=requirement.copy(),actual_obstacle='검증용 실제 장애',required_change='검증용 변경 규모',adjacent_comparison='검증용 인접 단계 비교',self_strength_excluded=True,situation_hash=event.get('situation_hash',slot.get('situation_hash')),action_text=action)
        for choice in event['choices']:
            choice.setdefault('requirement',dict(difficulty=event.get('difficulty','보통'),reason='검증용 요구 수준'))
            attach(choice,choice['requirement'],choice['response']['action'])
            if choice.get('mode')=='project':
                spec=choice['project_spec'];attach(spec,dict(difficulty=spec['completion_level'],reason=spec['completion_reason']),choice['response']['action'])
        if event.get('opponent'):
            opponent=event['opponent'];opponent.setdefault('requirement',dict(difficulty=event.get('difficulty','보통'),reason='검증용 상대 요구 수준'));attach(opponent,opponent['requirement'],opponent['action'])

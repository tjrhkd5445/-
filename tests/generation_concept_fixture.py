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
    return module.review(state,payload,api)


def final_linkage(event,slot,e):
    module=e.dependency('사건반복검수')
    if module.linkage_required(slot):
        for choice,row in zip(event['choices'],linkage_rows(slot)):
            choice['field_linkage_review']=dict(row,concept_review_hash=module.digest(slot['concept_review']),action_text=choice['response']['action'],speech_text=choice['speech'])

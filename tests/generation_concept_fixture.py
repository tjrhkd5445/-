"""기존 생성 테스트가 새 사전검수 단계를 명시적으로 통과하도록 돕는다."""
def approve(state,slot_id,e,api):
    module=e.dependency('사건반복검수');view=module.context(state)
    concept={'actor':'시험 담당자','issue':'시험 쟁점 '+slot_id,'obstruction':'시험 장애 '+slot_id,'resolution':'시험 해결 '+slot_id}
    return module.review(state,{'slot_id':slot_id,'reference_hash':view['reference_hash'],'comparison_hash':view['comparison_hash'],
                               'concept':concept,'repeated_ids':[],'distinct_reason':'다른 시험 슬롯과 독립적인 작업 검증'},api)

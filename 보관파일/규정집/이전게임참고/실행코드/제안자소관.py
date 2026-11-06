"""신규 선택지의 업무 소관 및 작성자 검토 근거 검수."""
def validate(state,choice):
    rule=state['rules'].get('proposer_jurisdiction',{})
    if state['period']['turn']<rule.get('effective_from_turn',10**9):
        return
    person=next((p for p in state['portraits'] if p['name']==choice.get('proposer_name')),None)
    if person is None:
        raise ValueError('소관 검수: 미등록 제안자')
    review=choice.get('jurisdiction_review',{})
    if review.get('office')!=person['office']:
        raise ValueError('소관 검수: 제안자의 현직책 확인 필요')
    allowed=rule['office_domains'].get(person['office'],[])
    if review.get('domain') not in allowed:
        raise ValueError('소관 검수: 해당 직책의 승인 업무 분야가 아님')
    if not isinstance(review.get('basis'),str) or not review['basis'].strip():
        raise ValueError('소관 검수: 제안 내용과 직무 권한의 연결 근거 필요')

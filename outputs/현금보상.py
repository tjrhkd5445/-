"""일회성 현금 보상. 추가 추첨·감쇠·부담별 증폭 없이 확정 등급만 사용한다."""
def income(state,plan,grade):
    if plan.get('cash_reward') is True:return state['rules']['cash_reward_policy']['income_by_grade'][grade]
    return plan.get('cash_income',0) if grade in ('성공','대성공','초성공') else 0

def validate(plan,war=False):
    if 'cash_reward' in plan and type(plan['cash_reward']) is not bool:raise ValueError('현금 등급보상 여부는 참/거짓')
    if war and plan.get('cash_reward'):raise ValueError('전투 자체는 단계·지속력만 정산·배상금 협상은 별도 사건')
    if any(t.get('target')=='현금' for t in plan.get('targets',[])):raise ValueError('현금은 국정 주사위/감쇠 대신 cash_reward로 정산')
    if plan.get('cash_income',0):raise ValueError('신규 사건 현금보상은 고정금액 대신 cash_reward:true·정기수입은 별도 등록')

def validate_consideration(payload):
    included=any(c.get('effect_plan',{}).get('cash_reward') for e in payload['events'] for c in e['choices'])
    if not included and payload.get('cash_reward_considered') is not True:raise ValueError('사건 묶음 생성 시 현금 보상 편성 가능성 확인 필요·매턴 강제 편성 아님')

from 게임자료 import RecoveryRequired

def validate_front(plan):
    if plan.get('front_operation') and not plan.get('war_status_only'):raise ValueError('전쟁 전황전용 계획 필요')

def apply_front(state,operation):
    if state['peace_state']['status']!='전쟁 중':raise ValueError('평시 전쟁진행 금지')
    raise RecoveryRequired('당시 상세 배속·기지·전선단계 원본 미복구')

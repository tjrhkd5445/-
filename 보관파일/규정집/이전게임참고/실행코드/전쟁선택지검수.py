from 판정유형 import validate_interaction,is_completion,has_actual_opponent

def validate_war_choice_diversity(state,event):
    if event.get('event_kind')=='war' and not is_completion(event) and state['peace_state']['status']!='전쟁 중':raise ValueError('평시 전쟁 사건 자동 편성 금지')
    if event.get('event_kind')=='war' or event.get('event_kind')=='history' or is_completion(event) or has_actual_opponent(event):validate_interaction(state,event)
    if is_completion(event):return
    if len(event.get('choices',[]))!=3:raise ValueError('선택지는3개')
    if any(c.get('nonopposed_reason')=='3번이므로' for c in event['choices']):raise ValueError('번호에 따른 비대항 지정 금지')

"""중국전쟁의 지정 단계에 한정된 준비성과. 각 적용처는 최초1회만 사용한다."""
def eligible(state,event,action):
    if not event or event.get('event_kind')!='war' or not action:return None
    entry=next((b for b in state['explicit_bonuses'] if b['keyword']=='중국전쟁'),None)
    if not entry or not entry.get('active'):return None
    from 작전보정 import stage_context,air_available
    project,stage=stage_context(state,event)
    if project.get('preparation_scope')!='china-war-planning250' or project.get('enemy')!='중화민국':return None
    front=event.get('front_id');number=stage['number']
    choice=event['choices'][action['choice']-1];context=choice.get('effect_plan',{}).get('preparation_context',{})
    key=None
    if front=='front2' and number==2 and context.get('beachhead_air_support') and air_available(state,project,stage,'player'):
        key='air_front2_stage2'
    elif (front,number) in [('front1',8),('front2',7)] and context.get('supply_interdiction'):
        key='supply_'+front+'_stage'+str(number)
        evidence=entry['verified_bottlenecks'].get(key)
        if not isinstance(evidence,dict) or evidence.get('verified') is not True or not evidence.get('evidence'):return None
    if key in entry.get('used',[]):return None
    return key


def consume(state,key):
    entry=next(b for b in state['explicit_bonuses'] if b['keyword']=='중국전쟁')
    if key in entry['used']:raise ValueError('이미 사용한 중국전쟁 준비 보정')
    entry['used'].append(key)

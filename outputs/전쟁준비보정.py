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


def award_from_event(state,event,choice,grade):
    award=choice.get('effect_plan',{}).get('campaign_preparation_award')
    if not award or grade not in ('성공','대성공','초성공'):return
    if event.get('event_kind')!='special' or award.get('scope')!='china-war-planning250':raise ValueError('준비계획 특별사건만 보정 조건을 확정할 수 있음')
    entry=next(b for b in state['explicit_bonuses'] if b['keyword']=='중국전쟁')
    allowed={'supply_front1_stage8','supply_front2_stage7'}
    if set(award.get('conditions',[]))!=allowed or not award.get('evidence'):raise ValueError('정저우·우한 계획 근거 필요')
    for key in allowed:entry['verified_bottlenecks'][key]={'verified':True,'evidence':award['evidence'],'source_event':event['id'],'grade':grade,'verification_basis':'사용자 승인: 작전계획 논의 성공 이상으로 적용조건 충족'}

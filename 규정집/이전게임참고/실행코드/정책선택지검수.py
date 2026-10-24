"""정책경쟁의 국정 조합·주된 보상 분야 중복 차단."""
def validate(state,event):
    rule=state['rules'].get('policy_choice_distinctness',{})
    if state['period']['turn']<rule.get('effective_from_turn',10**9) or event.get('interaction_type')!='policy_competition':return
    combinations=set();rewards=set()
    for choice in event['choices']:
        fields=choice['bonus_basis']['national_fields']
        signature=frozenset(fields)
        if len(fields)!=2 or len(signature)!=2:raise ValueError('정책경쟁: 서로 다른 국정 두 분야 필요')
        if signature in combinations:raise ValueError('정책경쟁: 국정 보정 조합 중복·순서/파벌 변경은 차별화 아님')
        combinations.add(signature)
        targets=choice['effect_plan'].get('targets',[])
        positive=[i for i,t in enumerate(targets) if t.get('domain','national')=='national' and t.get('success_sign',1)>0]
        index=choice.get('primary_reward_index',positive[0] if positive else None)
        if index not in positive:raise ValueError('정책경쟁: 주된 국정 보상 분야 명시 필요')
        target=targets[index]['target']
        if target in rewards:raise ValueError('정책경쟁: 주된 국정 보상 분야 중복')
        rewards.add(target)

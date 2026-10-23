"""선택지 구조값을 표시문으로 변환. 추첨·추론·상태변경 없음."""
from 판정유형 import is_war

def validate_reporter_first_choice(state,event):
    """적용 턴부터 1번 제안자 일치를 검사하며 공개된 과거 선택지는 보존한다."""
    rule=state['rules'].get('reporter_first_choice',{})
    if state['period']['turn']<rule.get('effective_from_turn',251):return
    choices=event.get('choices',[])
    if not event.get('reporter') or not choices or choices[0].get('proposer_name')!=event['reporter']:
        raise ValueError('1번 선택지 제안자는 보고자와 같아야 합니다: '+str(event.get('id','')))

def cost_period_display(choice):
    """공개 사업안의 기본값과 최소값을 함께 표시한다. 기간 단위는 분기."""
    plan=choice['effect_plan']
    if plan.get('stage')!='project_start':return ''
    spec=plan['project_spec'];cash=spec['cash'];schedule=spec['schedule']
    return (f"**비용·기간:** 현금 {cash['base']} (최소 {cash['min']}) / "
            f"{schedule['base']}분기 (최소 {schedule['min']}분기)<br>")

def validate_choice_heading(state,choice,number,rendered):
    """보고자와 제안자가 같아도 이름·현직책·파벌을 생략하지 않는다."""
    from 제안자소관 import validate as validate_jurisdiction
    validate_jurisdiction(state,choice)
    person=next(p for p in state['portraits'] if p['name']==choice['proposer_name'])
    office=person['office_display']
    party=person.get('faction')
    if not office or not party or party not in office:
        raise ValueError('선택지 제안자의 현직책·파벌 표시 누락')
    def escape(value):return str(value).replace('|',r'\|').replace('\n','<br>')
    expected=f"**{number}. {escape(person['name']+' '+office)} — {escape(choice['title'])}**<br>"
    if not rendered.startswith(expected):
        raise ValueError('선택지 제목은 번호·이름·현직책·파벌·제목을 모두 표시해야 합니다')

def expected_effect(state,event,choice):
    plan=choice['effect_plan'];parts=[]
    if is_war(event):
        from 전쟁전술 import select
        tactic=select(state,event,choice)
        if tactic:
            parts=[]
            for grade,(advance,loss) in tactic['outcomes'].items():
                movement=f'{advance}단계 진군' if advance>0 else f'{-advance}단계 후퇴' if advance<0 else '유지'
                parts.append(grade+': '+movement+(f'·지속력 −{loss}' if loss else ''))
            return f"전술 {tactic['modifier']:+} / "+' / '.join(parts)
        ident=plan.get('war_project_id') or event.get('war_project_id')
        p=next(p for p in state['projects'] if p['id']==ident)
        if p.get('attacker_side','player')=='enemy':
            return '대실패: 적 2단계 진군 / 실패: 적 1단계 진군 / 성공: 적 유지·지속력 −1 / 대성공: 적 1단계 후퇴·지속력 −2'
        return '대실패: 1단계 후퇴·지속력 −2 / 실패: 유지·지속력 −1 / 성공: 1단계 진군 / 대성공: 2단계 진군'
    for index,target in enumerate(plan.get('targets',[])):
        name=((target.get('country','')+' ') if target.get('country') else '')+target['target']
        success=target.get('success_sign',1);failure=target.get('failure_sign',-1)
        text=name+(' 증가' if success>0 else ' 감소' if success<0 else ' 변동 없음')
        burden=choice.get('burden_profile')
        if success>0 and burden is not None and index==burden.get('primary_reward_index'):
            text+=' '+['작음','보통','큼','매우 큼'][burden['points']]
        parts.append(text)
    if plan.get('stage')=='project_start':
        cash=plan['project_spec']['cash']
        parts.append(f"현금 기본 {cash['base']} 소모")
        parts.append('장기사업 착수')
    else:parts.append(f"현금 {plan.get('cash_cost',0)}")
    if plan.get('cash_reward'):
        values=state['rules']['cash_reward_policy']['income_by_grade']
        parts.append(f"현금 +{values['성공']}~{values['초성공']}")
    elif plan.get('cash_income'):parts.append(f"현금 {plan['cash_income']} 획득")
    party=choice['bonus_basis'].get('political_faction');kind=event['interaction_type']
    if kind=='actual_opposition':opponents=[event['actual_opponent']['bonus_basis'].get('political_faction')]
    elif kind=='policy_competition':opponents=[c['bonus_basis'].get('political_faction') for c in event['choices'] if c is not choice]
    else:opponents=[]
    if party:
        rivals=list(dict.fromkeys(p for p in opponents if p and p!=party))
        if rivals:
            text='·'.join(party+'↔'+rival for rival in rivals)
            if len(set(opponents))>1:text+='(최종 비교 상대와 이동)'
            parts.append(text)
    if kind=='actual_opposition' and not is_war(event):
        country=event['actual_opponent'].get('country');delta={'hardline':-1,'negotiate':1,'avoid':0}.get(choice.get('stance'),0)
        if country and choice.get('stance')=='hardline':parts.append(f'{country} 태도 **성패와 무관하게 −1**')
        elif country and choice.get('stance')=='negotiate':parts.append(f'{country} 태도 **성공 시 +1·실패 시 0**')
    if plan.get('campaign_preparation_award'):parts.append('성공 이상: 중국전쟁 정저우·우한 보급차단 +1 각각1회 조건 충족')
    # 특수 달성명은 실제 성공 시 상태변경 경로에만 붙인다. 별도 서술문을 만들지 않는다.
    for update in plan.get('state_updates',[]):
        if update.get('achievement'):parts.append(update['achievement']+' 달성')
    return ' · '.join(parts)

def choice_display(state,event,choice):
    if event.get('capacity_contract'):
        from 사건역량 import validate
        validate(event)
        index=event['choices'].index(choice)
        return dict(event['capacity_contract']['choices'][index]['display'])
    person=next(p for p in state['portraits'] if p['name']==choice['proposer_name'])
    basis=choice['bonus_basis'];kind=event['interaction_type'];war=is_war(event)
    if kind=='nonopposed':
        dc=choice['dc'];label=next((name for name,value in state['rules']['difficulty'].items() if value==dc),'사용자 지정')
        difficulty=f'{label}·DC{dc}';opposition='비대항'
    else:
        adjustment=choice.get('difficulty_adjustment',0)
        label=next((name for name,value in state['rules']['opposed_difficulty'].items() if value==adjustment),'사용자 지정')
        difficulty=label+'·DC 없음';opposition='개별대항' if kind=='policy_competition' else '실제대항'
    if war:
        from 작전보정 import calculate
        op=calculate(state,event,choice)
        fields='·'.join(op['military_fields']) or '지원 가능한 군종 없음'
        return dict(proposer=person['name']+' '+person['office_display'],title=choice['title'],mode='즉시',difficulty=difficulty,opposition=opposition,speech=choice['speech'],basis='작전 보정: '+fields+' / 병력·운용능력·장비 전력비·대표 지형',expected_effect=expected_effect(state,event,choice))
    fields='·'.join(basis['national_fields']);country=basis.get('national_country')
    text=((country+' ') if country else '')+fields
    if not war:
        if basis.get('political_faction'):text+=' / '+basis['political_faction']
        countries=basis.get('cooperating_countries') or ([basis['cooperating_country']] if basis.get('cooperating_country') else [])
        if countries:text+=' / '+ '·'.join(countries)+' 태도'
    return dict(proposer=person['name']+' '+person['office_display'],title=choice['title'],mode='장기' if choice['effect_plan'].get('stage')=='project_start' else '즉시',difficulty=difficulty,opposition=opposition,speech=choice['speech'],basis=text,expected_effect=expected_effect(state,event,choice))

def actual_opponent_bonus(state,event):
    """실제 판정과 같은 기준으로 상대 보정만 조회. 주사위·우리 난이도는 제외."""
    from 판정지원 import mechanical_basis,named_bonuses
    actual=event['actual_opponent']
    if event.get('capacity_contract'):
        fixed=event['capacity_contract']['opponent'];parts={**fixed['basic'],**fixed['modifiers']}
        operation=event['capacity_contract']['choices'][0].get('operation')
        if operation and operation['applied_to']=='enemy':parts['작전 보정']=operation['total']
        total=sum(parts.values())
        return {'components':parts,'total':total,'labels':', '.join(parts) or '없음','values_text':' '.join(f'{v:+g}' for v in parts.values()) or '+0','total_text':f'{total:+g}점'}
    parts=mechanical_basis(state,actual['bonus_basis'],event)
    reviews=actual.get('bonus_review',[])
    if reviews:
        named,_=named_bonuses(state,reviews)
        parts.update(named)
    if is_war(event):
        from 작전보정 import calculate
        operation=calculate(state,event,event['choices'][0])
        if operation['applied_to']=='enemy':parts['작전 보정']=operation['total']
    total=sum(parts.values())
    return {'components':parts,'total':total,'labels':', '.join(parts) or '없음','values_text':' '.join(f'{v:+g}' for v in parts.values()) or '+0','total_text':f'{total:+g}점'}

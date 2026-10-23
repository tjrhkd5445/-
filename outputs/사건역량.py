"""유형 대응·공개 시점 고정값·극단등급 구성 기록. 확률 사건은 다루지 않는다."""
import copy
from 게임자료 import digest

GRADES=('초실패','대실패','실패','성공','대성공','초성공')
SUCCESS=('성공','대성공','초성공')
CAPACITIES=('행정운영','사법·권리구제','공공감사·청렴','치안·수사','노동·고용','구휼·사회보장','교육·인력양성','의료·보건','공공정보·언론','통신운영','문화·종교','토지·주거','통계·정책평가','공공협의·의견수렴','농림수산·식량','산업·자원·에너지','교통·물류','통상·해외조달','금융·통화','재정·조세','국가사업 집행','연구·기술개발','표준·품질관리','공정거래·소비자보호','산업안전·재난대응','외교·조약·재외보호','군정·인력동원','군수개발·지원','육군 지상작전','해군·상륙작전','항공작전·운항')
GROUPS={
 '정': [('행정','행정운영'),('법률·권리구제','사법·권리구제'),('부패·권한남용','공공감사·청렴'),('치안·수사','치안·수사'),('노동·고용','노동·고용'),('구휼·사회보장','구휼·사회보장'),('교육','교육·인력양성'),('의료·위생','의료·보건'),('공공정보·언론','공공정보·언론'),('통신망','통신운영'),('문화·종교','문화·종교'),('토지·주거','토지·주거'),('통계·정책평가','통계·정책평가')],
 '경': [('농림수산·식량','농림수산·식량'),('산업·자원·에너지','산업·자원·에너지'),('물가·생필품','산업·자원·에너지'),('유통·수송','교통·물류'),('무역','통상·해외조달'),('금융·증권','금융·통화'),('통화·대외결제','금융·통화'),('조세·국고','재정·조세'),('공공사업','국가사업 집행'),('연구·기술','연구·기술개발'),('표준·품질','표준·품질관리'),('거래·소비자보호','공정거래·소비자보호'),('산업안전·재해','산업안전·재난대응')],
 '외': [('국가 간 관계·요구','외교·조약·재외보호'),('영토·국경·주권·관할권 분쟁','외교·조약·재외보호'),('조약·협정','외교·조약·재외보호'),('안보·군사협력','외교·조약·재외보호'),('통상·제재','통상·해외조달'),('해외 국민·민간재산 보호','외교·조약·재외보호'),('국제기구·회의','외교·조약·재외보호'),('역사사건 대외입장','외교·조약·재외보호')],
 '군': [('군 조직·인사','군정·인력동원'),('모집·동원준비','군정·인력동원'),('군인 공통교육','군정·인력동원'),('지상 교리·훈련','육군 지상작전'),('함대·상륙훈련','해군·상륙작전'),('항공 교리·훈련','항공작전·운항'),('장비 개발·생산·획득','군수개발·지원'),('보급·정비·비축·시설','군수개발·지원'),('군기·장병 처우','군정·인력동원'),('시설 사고','산업안전·재난대응'),('함정 운항사고','해군·상륙작전'),('항공기 운항사고','항공작전·운항')],
 '중': [('현안 심의·자문','공공협의·의견수렴'),('청원·민선 의견','공공협의·의견수렴'),('정부 보고 질의','공공협의·의견수렴'),('지출·계약 검증','공공감사·청렴'),('자료제출·열람권·비밀범위','사법·권리구제'),('심의결과 공개','공공정보·언론'),('심의절차','공공협의·의견수렴'),('이해충돌','공공감사·청렴')],
 '해': [('현지정부 협약·관할 협의','외교·조약·재외보호'),('행정·기록 인계','행정운영'),('치안 인계','치안·수사'),('주민 권리·재산권','사법·권리구제'),('개별 재산기록','행정운영'),('감독·계약 검증','공공감사·청렴'),('연결 수송·시설','교통·물류'),('운송사고 접수·통제','교통·물류'),('의료 인계','의료·보건'),('통상권익','통상·해외조달')],
 '전': [('육군','육군 지상작전'),('해군','해군·상륙작전'),('공군','항공작전·운항')]
}
TYPE_MAP={field+'/'+name:capacity for field,rows in GROUPS.items() for name,capacity in rows}

def score(count):
    if type(count) is not int or count<0:raise ValueError('구성 수는 0 이상 정수')
    return 0 if not count else 1 if count<=3 else 2 if count<=6 else 3 if count<=10 else 4 if count<=15 else 5

def refresh(item):
    pos=len(item['components']);neg=len(item['negative_components'])
    item.update(component_count=pos,negative_component_count=neg,positive_bonus=score(pos),negative_bonus=-score(neg),bonus=score(pos)-score(neg))

def enabled(state):return state['rules'].get('event_capacity_system',{}).get('enabled',False)

def contract(event):return event.get('capacity_contract')

def _signature(event):
    return digest({k:v for k,v in event.items() if k!='capacity_contract'})

def validate(event):
    frozen=contract(event)
    if not frozen or frozen['event_signature']!=_signature(event):raise ValueError('공개 사건 구성·선택지 변경: 새 자유행동 조건 확정 필요')
    if frozen['seal']!=digest({k:v for k,v in frozen.items() if k!='seal'}):raise ValueError('확정 보정 변경 금지')

def war_types(state,event):
    from 작전보정 import stage_context,air_available
    project,stage=stage_context(state,event,event['choices'][0]);fields=stage['military_fields'];force=stage['forces']['player']
    result=[]
    if '육군' in fields and force['personnel']>0:result.append('전/육군')
    if '해군' in fields and any(int(n*force.get('equipment_readiness',{}).get('ships',1))>0 for n in force['ships'].values()):result.append('전/해군')
    if '공군' in fields and air_available(state,project,stage,'player'):result.append('전/공군')
    if not result:raise ValueError('실제 참여 군종 없는 전쟁 사건')
    return result

def _names(state,types):
    mapping=state['rules']['event_capacity_system']['type_map']
    if not types or any(t not in mapping for t in types):raise ValueError('미등록 사건 유형: 먼저 유형 대응 등록 필요')
    return list(dict.fromkeys(mapping[t] for t in types))

def _mods(state,names):
    registry={x['keyword']:x for x in state['capacity_registry']}
    values={n:registry[n]['bonus'] for n in names}
    total=sum(values.values());adjust=max(-5,min(5,total))-total
    if adjust:values['역량 합계 한도 조정']=adjust
    return values

def freeze(state,event):
    """새 사건 prepare에서만 호출. 기존 공개 사건에는 소급 호출하지 않는다."""
    if not enabled(state):return
    if contract(event):validate(event);return
    from 판정유형 import is_war
    from 판정지원 import mechanical_basis,named_bonuses,tier
    from 수치효과 import reward_sides
    war=is_war(event)
    if not event.get('occurrence_basis') or not event.get('resolution_scope'):raise ValueError('발생 근거·판정 범위 사전 공개 필요')
    if war:
        event['activity_types']=war_types(state,event)
        label='·'.join(t.split('/')[1][0] for t in event['activity_types'])+'군 작전'
        event['title']=label+' — '+event['title'].split(' — ')[-1]
    data={'version':1,'published_turn':state['period']['turn'],'choices':[],'sovereign_bonus':0 if war else tier(state['national']['황권'])}
    data['effect_rules']=copy.deepcopy({k:state['rules'][k] for k in ('improvement13','cash_reward_policy') if k in state['rules']})
    for choice in event['choices']:
        types=event.get('activity_types',[])+choice.get('activity_types',[])
        names=_names(state,types);target=choice.get('record_capacity',event.get('record_capacity'))
        if target not in names:raise ValueError('구성 기록 대상은 적용 역량 중 하나로 사전 지정')
        basic=mechanical_basis(state,{**choice['bonus_basis'],'sovereign_explicit_addition':False},event)
        mods=_mods(state,names);operation=None;tactic=None
        if war:
            from 작전보정 import calculate
            from 전쟁전술 import select
            operation=calculate(state,event,choice);tactic=select(state,event,choice)
        difficulty=0 if event['interaction_type']=='nonopposed' else choice.get('difficulty_adjustment',0)
        cost=choice['effect_plan'].get('cash_cost',0)
        outcome={g:{'national_loss_or_reward_die':reward_sides(state,g,choice['reward_kind']),
                    'targets':copy.deepcopy(choice['effect_plan'].get('targets',[]))} for g in GRADES}
        for g,out in outcome.items():
            out['dice']=[]
            for i,target_effect in enumerate(out['targets']):
                die=out['national_loss_or_reward_die']
                burden=choice.get('burden_profile')
                if burden is not None and g in SUCCESS:
                    from 부담보상 import sides as burden_sides
                    applied=burden if i==burden['primary_reward_index'] and target_effect.get('success_sign',1)>0 else {**burden,'points':0}
                    die=burden_sides(state,g,applied)
                out['dice'].append(die)
        # 효과는 원래 effect_plan/부담/특수 규칙과 함께 고정한다. 숫자를 미리 추첨하지 않는다.
        from 선택지표시 import choice_display
        from 전쟁공개표시 import choice_details
        saved_display=choice_display(state,event,choice);saved_war_display=choice_details(state,event,choice)
        data['choices'].append({'display':saved_display,'war_display':saved_war_display,'types':list(dict.fromkeys(types)),'capacities':names,'modifiers':mods,'basic':basic,'difficulty':difficulty,
            'record_capacity':target,'operation':operation,'tactic':tactic,'cash_cost':cost,'outcomes':outcome,
            'total':sum(basic.values())+sum(mods.values())+difficulty+(operation['total'] if operation and operation['applied_to']=='player' else 0)+(tactic['modifier'] if tactic else 0)})
    if event.get('actual_opponent'):
        other=event['actual_opponent'];basic=mechanical_basis(state,other['bonus_basis'],event)
        mods,_=named_bonuses(state,other.get('bonus_review',[]))
        data['opponent']={'basic':basic,'modifiers':mods,'total':sum(basic.values())+sum(mods.values())}
    data['event_signature']=_signature(event);data['seal']=digest(data);event['capacity_contract']=data

def freeze_action(state,event,action):
    if not contract(event):return
    validate(event)
    custom=bool(action.get('custom_effect_plan') or action.get('user_instruction') or action.get('named_bonuses'))
    if not custom:return
    if not action.get('assessment'):raise ValueError('자유행동 실행 가능성·활동 검토 필요')
    draft=copy.deepcopy(event);draft.pop('capacity_contract');choice=draft['choices'][action['choice']-1]
    # 재구성은 플레이어 원문과 사전 평가에 한정한다. 원래 상대값은 유지한다.
    if action.get('custom_effect_plan'):choice['effect_plan']=copy.deepcopy(action['custom_effect_plan'])
    replacement=action.get('activity_types')
    if replacement is not None:
        if not action.get('user_instruction'):raise ValueError('활동 변경 자유행동 원문 필요')
        draft['activity_types']=replacement;choice['activity_types']=[]
    if action.get('record_capacity'):choice['record_capacity']=action['record_capacity']
    # 자유행동의 공개 스냅샷은 선택한 실행안만 재구성한다. 다른 경쟁안은 원본 유지.
    draft['choices']=[copy.deepcopy(choice) for _ in draft['choices']]
    freeze(state,draft)
    row=copy.deepcopy(contract(draft)['choices'][action['choice']-1])
    requested=list(dict.fromkeys(action.get('named_bonuses',[])));reviews=action.get('bonus_review',[])
    if set(requested)!={r['keyword'] for r in reviews}:raise ValueError('명시 추가 역량만 검토')
    registry={x['keyword'] for x in state['capacity_registry']}
    for review in reviews:
        if review['keyword'] not in registry or type(review.get('apply')) is not bool or not review.get('reason'):raise ValueError('추가 역량 적용·제외 근거 필요')
        if review['apply'] and review['keyword'] not in row['capacities']:row['capacities'].append(review['keyword'])
    row['modifiers']=_mods(state,row['capacities'])
    row['record_capacity']=action.get('record_capacity',row['record_capacity'])
    if row['record_capacity'] not in row['capacities']:raise ValueError('자유행동 기록 대상 오류')
    row['total']=sum(row['basic'].values())+sum(row['modifiers'].values())+row['difficulty']+(row['operation']['total'] if row['operation'] and row['operation']['applied_to']=='player' else 0)+(row['tactic']['modifier'] if row['tactic'] else 0)
    row['instruction_signature']=digest({k:v for k,v in action.items() if k!='capacity_override'})
    row['seal']=digest(row)
    action['capacity_override']=row


def row_for(event,action):
    validate(event)
    override=action.get('capacity_override')
    if override:
        if override.get('seal')!=digest({k:v for k,v in override.items() if k!='seal'}):raise ValueError('자유행동 확정 보정 변경')
        if override['instruction_signature']!=digest({k:v for k,v in action.items() if k!='capacity_override'}):raise ValueError('자유행동 확정 후 입력 변경')
        return override
    if action.get('custom_effect_plan') or action.get('named_bonuses') or action.get('user_instruction'):raise ValueError('자유행동 조건 사전 확정 필요')
    return contract(event)['choices'][action['choice']-1]


def record(state,event,choice_number,grade,action=None):
    from 판정유형 import is_war
    if is_war(event):return None
    if grade not in ('초성공','초실패') or not contract(event):return None
    records=state.setdefault('capacity_component_history',[])
    if any(r['event_id']==event['id'] for r in records):return None
    row=row_for(event,action) if action and choice_number==action['choice'] else contract(event)['choices'][choice_number-1]
    target=row['record_capacity'];item=next(x for x in state['capacity_registry'] if x['keyword']==target)
    before=item['bonus'];negative=grade=='초실패';field='negative_components' if negative else 'components'
    title=event['choices'][choice_number-1]['title']
    # 실제 극단등급 발생 후에만 이름을 만든다. 출처 ID는 result에 별도 보존한다.
    import re
    subject=re.sub(r'\s+(확인|정비|정리|검토|점검)$','',title).strip()
    name=subject+(' 대응 미비' if negative else '' if subject.endswith(('체계','제도','법','협정')) else ' 체계')
    if name in item[field]:
        name=event['title']+' — '+name
        if name in item[field]:return None
    item[field].append(name);refresh(item)
    result={'event_id':event['id'],'executed_choice':choice_number,'capacity':target,'grade':grade,'component':name,'polarity':-1 if negative else 1,'before':before,'after':item['bonus']}
    records.append(result);return result


def display(event,number):
    if not contract(event):return ''
    validate(event);row=contract(event)['choices'][number-1]
    parts=['유형: '+' + '.join(row['types']), '자동 역량: '+' · '.join(f'{n} {v:+g}' for n,v in row['modifiers'].items()),
           '기본 보정: '+' · '.join(f'{n} {v:+g}' for n,v in row['basic'].items()),f"확정 합계 {row['total']:+g}",f"구성 기록 대상: {row['record_capacity']}"]
    if contract(event)['sovereign_bonus']:parts.append(f"황권 선언 시 +{contract(event)['sovereign_bonus']}")
    for g,outcome in row['outcomes'].items():
        targets='·'.join(t['target'] for t in outcome['targets'])
        effects=[]
        for target,die in zip(outcome['targets'],outcome['dice']):
            sign=target.get('success_sign',1) if g in SUCCESS else target.get('failure_sign',-1)
            effects.append(target['target']+(f' {sign:+}×D{die}' if sign else ' 변동0'))
        if effects:parts.append(g+': '+' · '.join(effects))
    from 판정유형 import is_war
    if is_war(event):
        parts=[p for p in parts if not p.startswith('구성 기록 대상:')]
        parts.append('전투별 역량 구성 추가 없음. 초성공 +1·초실패 −1을 '+row['record_capacity']+' 전훈점수에 누적하며 종전 후 군종별 평가')
    else:parts.append('초성공 긍정 구성 1개 / 초실패 부정 구성 1개·구체 기록은 판정 후')
    return '<br><br>**사전 확정 조건**<br>'+'<br>'.join(parts)


def validate_registry(state):
    if not enabled(state):return
    registry=state['capacity_registry'];names=[b['keyword'] for b in registry]
    if len(names)!=len(set(names)):raise ValueError('역량 중복 등록')
    members=[]
    for b in registry:
        for field in ('components','negative_components'):
            members+=b[field]
        expected=copy.deepcopy(b);refresh(expected)
        if any(expected[k]!=b.get(k) for k in ('component_count','negative_component_count','bonus','positive_bonus','negative_bonus')):raise ValueError('구성 개수와 저장 보정 불일치')
    members += [c for b in state.get('capacity_conditionals',[]) for c in b['components']]
    if len(members)!=len(set(members)):raise ValueError('구성 중복 편입')
    if any(n not in names for n in state['rules']['event_capacity_system']['type_map'].values()):raise ValueError('유형 대응 역량 미등록')

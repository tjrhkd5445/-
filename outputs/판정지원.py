"""확인된 공통 계산의 재구현. 과거 판정 재추첨 기능은 제공하지 않는다."""
from 게임자료 import require_number,RecoveryRequired
from 보정공통 import normalize_reviews
from 판정유형 import is_war

def tier(score):
    score=require_number(score,'국정점수')
    return 0 if score<100 else 1 if score<150 else 2 if score<200 else int(score//100)+1

def faction_tier(score,state=None):
    score=require_number(score,'파벌점수')
    if state is not None:
        bands=state['rules'].get('political_faction_bands')
        if bands is None:return 0 if score<10 else min(4,int(score//10))
    else:
        bands=[{'min':0,'bonus':0},{'min':10,'bonus':1},{'min':20,'bonus':2},{'min':30,'bonus':3},{'min':50,'bonus':4},{'min':80,'bonus':5}]
    return next(row['bonus'] for row in reversed(bands) if score>=row['min'])

def attitude_tier(score):
    score=require_number(score,'대조선태도')
    return -2 if score<20 else -1 if score<40 else 0 if score<60 else 1 if score<80 else 2

def grade(m,opposed=False,state=None,turn=None):
    great,superior=(4,8) if opposed else (5,10)
    return '초성공' if m>=superior else '대성공' if m>=great else '성공' if m>=0 else '실패' if m>-great else '대실패' if m>-superior else '초실패'

def war_grade(margin,state=None):
    if state is not None:
        from 전쟁손실 import active
        if active(state):return grade(margin,opposed=True)
    return '대성공' if margin>=4 else '성공' if margin>=0 else '실패' if margin>-4 else '대실패'

def difficulty_table(state):return dict(state['rules']['difficulty'])

def attitude_countries(state,basis,disclosed_basis=None):
    """선택 전 공개한 국가 목록·개수만 사용. 자동 국가 선택이나 중복 합산은 하지 않는다."""
    if 'cooperating_countries' in basis:
        names=basis['cooperating_countries']
        count=basis.get('cooperating_country_count')
        if not isinstance(names,list) or any(not isinstance(n,str) for n in names):raise ValueError('태도 보정 국가 목록 필요')
        if type(count) is not int or count!=len(names):raise ValueError('선택 전 고정한 국가 개수 불일치')
        if basis.get('cooperating_country') and names!=[basis['cooperating_country']]:raise ValueError('단일/복수 국가 지정 충돌')
    else:
        names=[basis['cooperating_country']] if basis.get('cooperating_country') else []
    if len(set(names))!=len(names):raise ValueError('태도 보정 국가 중복 지정')
    registered={f['country'] for f in state['foreign']}
    if any(n not in registered for n in names):raise ValueError('태도 보정 국가 미등록')
    if disclosed_basis is not None and names!=attitude_countries(state,disclosed_basis):raise ValueError('선택 전 공개한 국가 목록·개수 변경 금지')
    return names

def mechanical_basis(state,basis,event=None):
    if is_war(event or basis):
        if basis.get('sovereign_explicit_addition'):raise ValueError('전쟁 선택지에는 황권보정 사용 불가')
        return {}
    fields=basis['national_fields']
    if len(fields)!=2 or len(set(fields))!=2:raise ValueError('서로 다른 관련 국정 두 분야 필요')
    country=basis.get('national_country')
    if country:
        record=next(x for x in state['foreign'] if x['country']==country)
        if record.get('scores') is None:raise RecoveryRequired(country+' 국정점수 미복구')
        table=record['scores']
    else:table=state['national']
    result={((country+' ') if country else '')+f:tier(table[f]) for f in fields}
    party=basis.get('political_faction')
    if party:
        record=next((x for x in state['factions'] if x['name']==party),None)
        if record is None:raise RecoveryRequired('미등록/과거 파벌 이름: '+party)
        result[party]=faction_tier(record['score'],state)
    if basis.get('sovereign_explicit_addition'):result['황권']=tier(state['national']['황권'])
    for cooperating in attitude_countries(state,basis):
        result[cooperating+' 태도']=attitude_tier(next(x for x in state['foreign'] if x['country']==cooperating)['attitude'])
    return result

def named_bonuses(state,reviews,event=None,action=None):
    registry={x['keyword']:x for x in state['explicit_bonuses']};mods={};excluded=[]
    for item in normalize_reviews(state,reviews):
        if not item['apply']:excluded.append(item['keyword']);continue
        if registry[item['keyword']].get('kind')=='campaign_preparation':
            from 전쟁준비보정 import eligible
            if not eligible(state,event,action):excluded.append(item['keyword']);continue
        mods[item['keyword']]=require_number(registry[item['keyword']]['bonus'],item['keyword']+' 유효보정')
    automatic=registry.get('중국전쟁',{})
    if automatic.get('automatic'):
        from 전쟁준비보정 import eligible
        if eligible(state,event,action):
            mods['중국전쟁']=automatic['bonus']
            excluded=[x for x in excluded if x!='중국전쟁']
    cap=state['rules']['capacity_bonus_system']['compression']['event_cap'];overflow=max(0,sum(mods.values())-cap)
    if overflow:mods['역량 합계 상한 조정']=-overflow
    return mods,excluded

def candidates(state,context):
    requested=context.get('requested',[]);registry={b['keyword']:b for b in state['explicit_bonuses']}
    return {'candidates':[registry[x] for x in dict.fromkeys(requested) if x in registry],'unregistered_requested':[x for x in requested if x not in registry],'negative_candidates':[x for x in state['negative_bonuses'] if x.get('active')]}

def compare(player_die,player_bonus,opponent_die,opponent_bonus,difficulty_adjustment=0):
    if not 1<=player_die<=10 or not 1<=opponent_die<=10:raise ValueError('대항 주사위는 D10')
    ours=player_die+player_bonus+difficulty_adjustment;other=opponent_die+opponent_bonus
    return {'player_final':ours,'opponent_final':other,'margin':ours-other,'grade':grade(ours-other,opposed=True)}

def compare_war(state,event,player_basis,enemy_basis,player_reviews,enemy_reviews,player_die,enemy_die,additional_budget_bonus=0,difficulty_adjustment=0,choice=None):
    """전쟁 중간 사건: 양측 국정·명시보정만. 파벌·태도·자동부정 제외. 추가예산·난이도 가감 허용."""
    from 판정유형 import validate_interaction,is_completion
    if not is_war(event) or is_completion(event):raise ValueError('전쟁 실제대항 사건 전용')
    validate_interaction(state,event)
    ours=mechanical_basis(state,player_basis,event=event)
    enemy=mechanical_basis(state,enemy_basis,event=event)
    from 작전보정 import calculate,stage_context
    project,_=stage_context(state,event)
    if enemy_reviews!=project.get('fixed_enemy_bonus_review',[]):raise ValueError('적 명시 보정은 전쟁 등록 목록만 사용')
    own_named,own_excluded=named_bonuses(state,player_reviews)
    enemy_named,enemy_excluded=named_bonuses(state,enemy_reviews)
    if type(additional_budget_bonus) is not int or not 0<=additional_budget_bonus<=state['rules']['additional_budget_bonus']['max_bonus_per_event']:raise ValueError('추가예산 보정 범위 오류')
    op=calculate(state,event)
    from 전쟁전술 import select
    tactic=select(state,event,choice)
    if tactic:op['tactic']=tactic
    own_op=op['total'] if op['applied_to']=='player' else 0
    enemy_op=op['total'] if op['applied_to']=='enemy' else 0
    result=compare(player_die,sum(ours.values())+sum(own_named.values())+additional_budget_bonus+own_op+(tactic['modifier'] if tactic else 0),enemy_die,sum(enemy.values())+sum(enemy_named.values())+enemy_op,difficulty_adjustment)
    result['operation_modifier']=op
    result['grade']=war_grade(result['margin'],state)
    result.update(player_basic_bonuses=ours,opponent_basic_bonuses=enemy,
                  player_named_bonuses=own_named,opponent_named_bonuses=enemy_named,
                  excluded_bonuses=own_excluded,opponent_excluded_bonuses=enemy_excluded)
    return result

"""턴 공통 정산·검수. 이야기는 구조 입력으로 받고 계산·추첨·표시는 재사용한다."""
import copy,hashlib,random,re
from 게임자료 import digest,RecoveryRequired
from 판정지원 import mechanical_basis,named_bonuses,grade,attitude_countries
from 판정유형 import interaction_type,validate_interaction,is_war
from 보정공통 import normalize_reviews
from 수치효과 import apply_national,signed_change,attenuation,pay,transfer_faction,reward_sides,project_start_adjustment,apply_foreign_annual_growth,SUCCESS
from 사업보정재사용 import remember,reuse
from 상대입장채택 import adoption
from 실제대항착수 import resolve as resolve_start

class Draws:
    """저장한 시드+고정 키로 재시도 시 같은 값을 재사용한다."""
    def __init__(self,seed):self.seed=seed;self.values={}
    def roll(self,key,sides):
        if type(sides) is not int or sides<1:raise ValueError('주사위 면수 오류')
        token=key+':D'+str(sides)
        if token not in self.values:
            seed=int(hashlib.sha256((self.seed+':'+token).encode()).hexdigest(),16)
            self.values[token]=random.Random(seed).randint(1,sides)
        return self.values[token]

def next_period(period,n=1):
    serial=period['year']*4+period['quarter']-1+n
    return {'turn':period['turn']+n,'year':serial//4,'quarter':serial%4+1,'phase':'사건 구성 중'}

def period_label(p):return f"{p['year']}년{p['quarter']}분기"
def due_turn(period,n):return period_label(next_period(period,n))
def reporter(state,office):
    rows=[p for p in state['portraits'] if p.get('office')==office]
    if len(rows)!=1:raise ValueError('담당 직책 확인 필요: '+office)
    return rows[0]['name']

def state_fingerprint(state,actions=None):
    # 적용판단과 숫자 변경 감지를 분리한다. 사용한 역량만 확인하고 구성목록/사진은 제외.
    keys=['period','national','reserve','factions','foreign','score_change_carry','projects','production','cash_system','annual_context','military_inventory_report','rules','current_events','peace_state','scheduled_events','aircraft_operations','capacity_registry','capacity_component_history','armistice_agreements']
    actions=actions if actions is not None else state.get('runtime',{}).get('pending',{}).get('actions',[])
    named=set();people=set()
    def collect(value):
        if isinstance(value,dict):
            for key,item in value.items():
                if key in ('named_bonuses','player_named_bonuses') and isinstance(item,list):named.update(x for x in item if isinstance(x,str))
                if key in ('bonus_review','saved_bonus_assessment') and isinstance(item,list):named.update(x['keyword'] for x in item if isinstance(x,dict) and x.get('keyword'))
                if key in ('reporter','proposer_name') and isinstance(item,str):people.add(item)
                collect(item)
        elif isinstance(value,list):
            for item in value:collect(item)
    collect(actions);collect(state.get('current_events',[]));collect(state.get('projects',[]))
    named.update(x['keyword'] for x in state.get('explicit_bonuses',[]) if x.get('automatic'))
    snapshot={k:state.get(k) for k in keys}
    snapshot['used_capacities']={x['keyword']:{k:x.get(k) for k in ('bonus','active','scope','activity_types','kind','used','verified_bottlenecks')} for x in state.get('explicit_bonuses',[]) if x['keyword'] in named}
    snapshot['used_people']={x['name']:{k:x.get(k) for k in ('office','faction')} for x in state.get('portraits',[]) if x['name'] in people}
    return digest(snapshot)

def changes_text(changes):return ' · '.join(f"{c['target']} **{c['before']}→{c['after']}**" for c in changes) or '변동 없음.'

def validate_events(state,events,required_fields=None):
    from 보고출력 import korean_speech_errors
    from 대사검수 import dialogue_errors
    if state['period']['turn'] >= state['rules'].get('character_dialogue',{}).get('effective_from_turn',10**9):
        for event in events:
            for item in [event]+event.get('choices',[]):
                if dialogue_errors(item.get('speech','')):raise ValueError('인물 대사에 진행자 관점 표현 혼입')
    if not isinstance(events,list) or not events:raise ValueError('한 번에 구성한 사건 목록 필요')
    ids=set();people={p['name']:p for p in state['portraits']};covered=set()
    for e in events:
        from 사건역량 import contract, validate as validate_capacity
        if contract(e):validate_capacity(e)
        for key in ['id','field','title','reporter','speech','interaction_type','choices']:
            if not e.get(key):raise ValueError('사건 필수값 누락: '+key)
        if e['id'] in ids:raise ValueError('사건 ID 중복')
        ids.add(e['id']);field=e.get('replaces_field',e['field'])
        if e.get('event_kind')!='special':
            if field in covered:raise ValueError('일반분야 중복 편성: '+field)
            covered.add(field)
        if e['reporter'] not in people:raise ValueError('보고자 미등록')
        from 중추원검수 import validate_council_reporter
        validate_council_reporter(state,e)
        if korean_speech_errors(e['speech']):raise ValueError('한국어 보고 대사 필요')
        if len(e['choices'])!=3:raise ValueError('선택지는3개')
        from 정책선택지검수 import validate as validate_policy_choices
        validate_policy_choices(state,e)
        from 선택지표시 import validate_reporter_first_choice
        validate_reporter_first_choice(state,e)
        validate_interaction(state,e)
        scheduled=next((x for x in state.get('scheduled_events',[]) if x.get('id')==e.get('scheduled_id',e['id'])),None)
        if scheduled and scheduled.get('war_result_locked'):
            if e['interaction_type']!='actual_opposition' or e.get('war_project_id')!=scheduled['war_project_id'] or e.get('peace_winner')!=scheduled['peace_winner'] or set(e.get('negotiation_topics',[]))!=set(scheduled['topics']):raise ValueError('강화협상은 승자가 요구하는 실제대항·점령지/포로/배상금 모두 명시')
            if e.get('demanding_side')!=scheduled['demanding_side']:raise ValueError('강화협상 요구측은 확정된 전쟁 승자')
        if e['interaction_type']=='actual_opposition':
            a=e.get('actual_opponent',{})
            for key in ['name','action','failure_effect','bonus_basis']:
                if not a.get(key):raise ValueError('실제 상대 공개값 누락: '+key)
            from 선택지표시 import actual_opponent_bonus
            actual_opponent_bonus(state,e)
            if a['bonus_basis'].get('sovereign_explicit_addition'):raise ValueError('상대안 황권 추가 금지')
            if a.get('country') and not is_war(e):
                expected=state['rules']['foreign_actual_opposition_support']['country_factions'][a['country']]
                if a['bonus_basis'].get('political_faction')!=expected or a['bonus_basis'].get('national_country')!=a['country']:raise ValueError('외국 실제상대의 국정·고정지지파벌 불일치')
        if e.get('event_kind')=='war_plan':raise ValueError('전쟁계획 정책경쟁 사건은 취소됨')
        if is_war(e) and state['peace_state']['status']!='전쟁 중':raise ValueError('평시 전쟁사건 금지')
        for c in e['choices']:
            for key in ['proposer_name','title','speech','bonus_basis','reward_kind','effect_plan']:
                if not c.get(key):raise ValueError('선택지 필수값 누락: '+key)
            if c['proposer_name'] not in people:raise ValueError('선택지 제안자 미등록')
            from 제안자소관 import validate as validate_jurisdiction
            validate_jurisdiction(state,c)
            party=people[c['proposer_name']].get('faction')
            if not is_war(e) and party and c['bonus_basis'].get('political_faction')!=party:raise ValueError('제안자 중앙파벌 보정 불일치')
            if e['interaction_type']=='actual_opposition' and not is_war(e) and party and party==e['actual_opponent']['bonus_basis'].get('political_faction'):raise ValueError('실제상대 지지파벌은 우리 제안자 제외')
            if korean_speech_errors(c['speech']):raise ValueError('한국어 선택지 대사 필요')
            if c['reward_kind'] not in ['immediate_free','immediate_paid']:raise ValueError('착수/즉시 성과유형 필요')
            mechanical_basis(state,c['bonus_basis'],e)
            attitude_countries(state,c['bonus_basis'])
            if e['interaction_type']=='nonopposed' and not isinstance(c.get('dc'),int):raise ValueError('비대항 DC 필요')
            plan=c['effect_plan']
            from 현금보상 import validate as validate_cash_reward
            validate_cash_reward(plan,is_war(e))
            burden=c.get('burden_profile')
            if burden is not None:
                if burden.get('version')!=1 or type(burden.get('points')) is not int or not 0<=burden['points']<=3 or burden['points']!=min(3,len(set(burden['types']))):raise ValueError('공개 부담 점수 오류')
                from 부담보상 import profile
                if profile(state,e,c)!=burden:raise ValueError('공개 코스트와 부담 보상 불일치')
            if is_war(e):
                ident=plan.get('war_project_id') or e.get('war_project_id')
                if not any(p['id']==ident and p.get('project_type')=='war_campaign' and p['status']=='진행 중' for p in state['projects']):raise ValueError('전쟁 선택지에 진행 중인 전쟁프로젝트 연결 필요')
                from 작전보정 import calculate,stage_context
                calculate(state,e,c)
                project,_=stage_context(state,e,c)
                if e.get('front_id') and e['field']!=next(f['label'] for p in state['projects'] if p['id']==ident for f in p.get('fronts',[]) if f['id']==e['front_id']):raise ValueError('전선 사건명은 등록된 전선 명칭과 일치해야 함')
                if e['actual_opponent'].get('bonus_review',[])!=project.get('fixed_enemy_bonus_review',[]):raise ValueError('전쟁 등록 때 확정한 적 명시 보정만 허용')
                if c.get('difficulty_adjustment') and (not c.get('difficulty_reason') or c.get('difficulty_category') not in ('weather','supply','coordination','user_directive')):raise ValueError('별도 난이도는 병력/장비/지형과 중복되지 않는 공개 사유 필요')
            for target in plan.get('targets',[]):
                if target.get('domain','national') not in ['national','foreign_national']:raise ValueError('국정 효과 대상 유형 미등록')
            if plan.get('stage')=='project_start':
                spec=plan.get('project_spec',{})
                for key in ['id','name','objective','completion_condition','completion_base_dc','cash','schedule','completion_effect_plan']:
                    if spec.get(key) is None:raise ValueError('장기 공개조건 누락: '+key)
                if e['interaction_type']=='actual_opposition' and not c.get('failure_execution'):raise ValueError('장기 실패집행 공개 필요')
        if e.get('event_kind')=='history':
            from 역사후보조회 import candidates
            # 연간 검토 후보는 발생분기를 확정하기 전에는 실제 사건으로 편성하지 않는다.
            valid={x['id'] for x in candidates(state['period']['year'],state['period']['quarter'],include_annual_review=False)}
            if e.get('history_candidate_id') not in valid:raise ValueError('해당분기 등록 역사후보만 사용 가능')
        topic=e.get('topic_key',e['title'])
        resolved=state.get('resolved_topics',[])
        if topic in resolved and not e.get('new_basis'):raise ValueError('이미 해결한 주제 재편성 금지')
    if required_fields and not set(required_fields)<=covered:raise ValueError('필수 사건 분야 누락: '+','.join(sorted(set(required_fields)-covered)))

def validate_actions(state,actions):
    if not actions:raise ValueError('선택 명령 목록 필요')
    events={e['id']:e for e in state['current_events']};seen=set()
    past=state['ledger'][f"turn{state['period']['turn']}"]['judgments']
    sovereign=sum(bool(j.get('sovereign_explicit')) for j in past)
    for a in actions:
        if a['event_id'] in seen:raise ValueError('같은 사건 중복 선택')
        seen.add(a['event_id'])
        if a['event_id'] not in events:raise ValueError('미처리 사건이 아님')
        if type(a.get('choice')) is not int or not 1<=a['choice']<=3:raise ValueError('선택지는1~3')
        from 사건역량 import contract, row_for
        if contract(events[a['event_id']]):
            row_for(events[a['event_id']],a)
            reviews=a.get('bonus_review',[])
        else:reviews=normalize_reviews(state,a.get('bonus_review',[]))
        requested=list(dict.fromkeys(a.get('named_bonuses',[])))
        if set(requested)!={x['keyword'] for x in reviews}:raise ValueError('플레이어가 명시한 역량만1회 판단해야 함')
        if is_war(events[a['event_id']]) and a.get('sovereign'):raise ValueError('전쟁 선택지에는 황권보정 사용 불가')
        sovereign+=bool(a.get('sovereign'))
        extra=a.get('extra_cash',0)
        if type(extra) is not int or not 0<=extra<=2:raise ValueError('추가예산은0~2')
        if a.get('custom_effect_plan') and not (a.get('user_instruction') and a.get('assessment')):raise ValueError('자유명령은 원문·실행계획 검토 필요')
    for project in state['projects']:
        if project.get('project_type')!='war_campaign' or not project.get('fronts') or project.get('status')!='진행 중':continue
        remaining={e['id'] for e in state['current_events'] if e.get('event_kind')=='war' and e.get('war_project_id')==project['id']}
        if remaining & seen and not remaining<=seen:raise ValueError('공유 지속력의 미완료 전선은 같은 묶음으로 판정해야 함')
    if sovereign>1:raise ValueError('황권 추가는 턴당1회')

def effect_raw(state,plan,g,kind,draws,key,duration=None,burden=None,frozen_outcomes=None):
    values=[]
    for i,t in enumerate(plan.get('targets',[])):
        sides=reward_sides(state,g,kind,duration)
        sign=t.get('success_sign',1) if g in SUCCESS else t.get('failure_sign',-1)
        if burden is not None and g in SUCCESS and kind!='project_completion':
            from 부담보상 import sides as burden_sides
            applied=burden if i==burden['primary_reward_index'] and sign>0 else {**burden,'points':0}
            sides=burden_sides(state,g,applied)
        if frozen_outcomes is not None:sides=frozen_outcomes[g]['dice'][i]
        if sign not in [-1,0,1]:raise ValueError('국정효과 부호 오류')
        raw=sign*draws.roll(key+':target:'+str(i),sides) if sign else 0
        values.append((t.get('domain','national'),t.get('country'),t['target'],raw))
    return values

def apply_effects(state,values):
    # 동일 대상의 우리 손실/상대 성과를 합산해 감쇠 순서에 따른 차이를 없앤다.
    totals={}
    for domain,country,field,raw in values:
        k=(domain,country,field);totals[k]=totals.get(k,0)+raw
    changes=[]
    for (domain,country,field),raw in totals.items():
        if domain=='national':state,c=apply_national(state,field,raw)
        else:
            f=next(f for f in state['foreign'] if f['country']==country)
            before=f['scores'][field];carry=state['score_change_carry']['foreign_national'][country]
            after,left,delta=signed_change(before,carry[field],raw,attenuation(before))
            f['scores'][field]=after;carry[field]=left;c={'target':country+' '+field,'before':before,'after':after,'change':delta}
        changes.append(c)
    return state,changes

def apply_public_updates(state,plan):
    if plan.get('campaign_stage_allocation'):
        from 전쟁계획 import apply_stage_allocation
        apply_stage_allocation(state,plan['campaign_stage_allocation'])
    allowed={'aircraft_operations','peace_state','recent_policy_results','manchurian_client_government239'}
    for u in plan.get('state_updates',[]):
        path=u['path'].split('.')
        if path[0] not in allowed:raise ValueError('공통 효과 외 상태변경 경로는 별도 명시 검토 필요: '+u['path'])
        dest=state
        for p in path[:-1]:dest=dest.setdefault(p,{})
        dest[path[-1]]=copy.deepcopy(u['value'])

def evaluate_case(state,event,action,draws):
    e=event;c=copy.deepcopy(e['choices'][action['choice']-1]);original=c
    if action.get('custom_effect_plan'):c['effect_plan']=copy.deepcopy(action['custom_effect_plan'])
    basis=copy.deepcopy(c['bonus_basis']);basis['sovereign_explicit_addition']=bool(action.get('sovereign'))
    basic=mechanical_basis(state,basis,e)
    named,excluded=({},[]) if e.get('capacity_contract') else named_bonuses(state,action.get('bonus_review',[]),e,action)
    from 사건역량 import contract, row_for
    frozen=contract(e); fixed=row_for(e,action) if frozen else None
    if fixed:
        basic=copy.deepcopy(fixed['basic']);named=copy.deepcopy(fixed['modifiers'])
        if action.get('sovereign'):basic['황권']=frozen['sovereign_bonus']
        excluded=[r['keyword'] for r in action.get('bonus_review',[]) if not r['apply']]
    from 전쟁준비보정 import eligible,consume
    preparation_key=eligible(state,e,action) if named.get('중국전쟁') else None
    extra=action.get('extra_cash',0)
    extra_bonus=extra;difficulty=0 if e['interaction_type']=='nonopposed' else c.get('difficulty_adjustment',0)
    if fixed:difficulty=fixed['difficulty']
    initial_cash=state['national']['현금'];initial_reserve=state['reserve']['score'];people={p['name']:p for p in state['portraits']}
    if extra:state,_=pay(state,extra,action.get('reserve_authorized',False),action.get('debt_authorized',False))
    die_sides=20 if e['interaction_type']=='nonopposed' else 10
    roll=draws.roll(e['id']+':player',die_sides);bonus=sum(basic.values())+sum(named.values())+extra_bonus
    operation=None
    if is_war(e):
        from 작전보정 import calculate
        operation=copy.deepcopy(fixed['operation']) if fixed else calculate(state,e,c)
        from 전쟁전술 import select
        tactic=copy.deepcopy(fixed['tactic']) if fixed else select(state,e,c)
        if tactic:
            bonus+=tactic['modifier']
            operation['tactic']=tactic
        if operation['applied_to']=='player':bonus+=operation['total']
    final=roll+bonus+difficulty;opponents=[];selected_opponent=None;adopted=action['choice'];applied=None
    if e['interaction_type']=='nonopposed':g=grade(final-c['dc'])
    else:
        competitors=([{'number':0,**e['actual_opponent']}] if e['interaction_type']=='actual_opposition' else
                     [{'number':i,'name':x['proposer_name'],'bonus_basis':x['bonus_basis']} for i,x in enumerate(e['choices'],1) if i!=action['choice']])
        for other in competitors:
            ob=copy.deepcopy(other['bonus_basis']);ob['sovereign_explicit_addition']=False
            bm=mechanical_basis(state,ob,e);nr=other.get('bonus_review',[]);nm,_=named_bonuses(state,nr)
            if frozen:
                opponent_fixed=frozen['opponent'] if other['number']==0 else frozen['choices'][other['number']-1]
                bm=copy.deepcopy(opponent_fixed.get('basic',{}));nm=copy.deepcopy(opponent_fixed.get('modifiers',{}))
            od=draws.roll(e['id']+':opponent:'+str(other['number']),10);amount=sum(bm.values())+sum(nm.values())
            if operation and operation['applied_to']=='enemy':amount+=operation['total']
            opponents.append({'option_number':other['number'],'name':other['name'],'die':od,'basic_bonuses':bm,'bonus_sum':amount,'final':od+amount,'political_faction':ob.get('political_faction')})
        selected_opponent=max(opponents,key=lambda o:(o['final'],-o['option_number']))
        g=grade(final-selected_opponent['final'],True)
        if e['interaction_type']=='policy_competition':
            d=adoption(action['choice'],final,opponents,e['interaction_type'],preserve_failure_grade=bool(frozen));adopted=d['adopted_choice'];applied=d['applied_grade']
    if is_war(e):
        from 판정지원 import war_grade
        from 전쟁계획 import settle_battle
        g=war_grade(final-selected_opponent['final'],state)
        plan=c['effect_plan'];cost=plan.get('cash_cost',0)
        if cost:state,_=pay(state,cost,action.get('reserve_authorized',False),action.get('debt_authorized',False))
        ident=plan.get('war_project_id') or e.get('war_project_id')
        changes=settle_battle(state,ident,g,e.get('front_id'),tactic=tactic)
        if preparation_key:consume(state,preparation_key)
    else:
        values=[];plan=c['effect_plan'];execution_grade=g;actual_c=c
        if e['interaction_type']=='policy_competition' and g not in SUCCESS:
            if not frozen:values+=effect_raw(state,plan,g,c['reward_kind'],draws,e['id']+':own-loss',burden=c.get('burden_profile'))
            actual_c=e['choices'][adopted-1];plan=actual_c['effect_plan'];execution_grade=applied
        execution_fixed=(frozen['choices'][adopted-1] if adopted!=action['choice'] else fixed) if frozen else None
        frozen_outcomes=execution_fixed['outcomes'] if execution_fixed else None
        starts=True
        if plan.get('stage')=='project_start':
            spec=plan['project_spec'];v=project_start_adjustment(spec['cash'],spec['schedule'],execution_grade)
            if e['interaction_type']=='actual_opposition':v=resolve_start(state,e,actual_c,spec,g);starts=v['starts']
            cost=v['cost'] if 'cost' in v else v['cash']
            if cost:state,_=pay(state,cost,action.get('reserve_authorized',False),action.get('debt_authorized',False))
            if starts:
                duration=v.get('duration',v.get('schedule'))
                if any(p['id']==spec['id'] for p in state['projects']):raise ValueError('사업 ID 중복')
                p={k:copy.deepcopy(v) for k,v in spec.items() if k not in ['cash','schedule','completion_effect_plan']}
                p.update(status='진행 중',project_type=spec.get('project_type','general'),start=period_label(state['period']),start_turn=state['period']['turn'],duration=duration,reward_duration_quarters=duration,due=due_turn(state['period'],duration),paid_cost=cost,
                         effect_plan=copy.deepcopy(spec['completion_effect_plan']),completion_automatic_bonus_basis={k:v for k,v in actual_c['bonus_basis'].items() if k!='sovereign_explicit_addition'},player_named_bonuses=list(action.get('named_bonuses',[])),reporter=actual_c['proposer_name'])
                remember(state,p,action.get('bonus_review',[]));state['projects'].append(p)
            values+=effect_raw(state,plan,execution_grade,actual_c['reward_kind'],draws,e['id']+':start-effect',burden=actual_c.get('burden_profile'),frozen_outcomes=frozen_outcomes)
        else:
            cost=plan.get('cash_cost',0)
            if cost:state,_=pay(state,cost,action.get('reserve_authorized',False),action.get('debt_authorized',False))
            values+=effect_raw(state,plan,execution_grade,actual_c['reward_kind'],draws,e['id']+':effect',burden=actual_c.get('burden_profile'),frozen_outcomes=frozen_outcomes)
        state,changes=apply_effects(state,values)
        if execution_grade in SUCCESS and starts:
            apply_public_updates(state,plan)
            if plan.get('completed_war_stages'):
                if not is_war(e):raise ValueError('전쟁 단계 진척은 전투 판정에서만 반영')
                from 전쟁계획 import complete_stages
                complete_stages(state,plan['war_project_id'],plan['completed_war_stages'])
        elif e['interaction_type']=='actual_opposition' or frozen:apply_public_updates(state,{'state_updates':plan.get('failure_state_updates',[])})
        from 현금보상 import income as cash_income_for_grade
        income=cash_income_for_grade(state,plan,execution_grade)
        if type(income) is not int or income<0:raise ValueError('공개 현금수입은0이상 정수')
        state['national']['현금']+=income
        if selected_opponent:
            ours=basis.get('political_faction');theirs=selected_opponent.get('political_faction')
            if ours and theirs and ours!=theirs:
                amount=draws.roll(e['id']+':faction',{'성공':1,'실패':1,'대성공':2,'대실패':2,'초성공':3,'초실패':3}[g])
                state,moves=transfer_faction(state,ours if g in SUCCESS else theirs,theirs if g in SUCCESS else ours,amount);changes+=moves
        if e['interaction_type']=='actual_opposition' and not is_war(e):
            country=e['actual_opponent'].get('country');stance=c.get('stance')
            if country and stance in ['hardline','negotiate','avoid']:
                f=next(f for f in state['foreign'] if f['country']==country);before=f['attitude'];f['attitude']=max(0,min(100,before+(-1 if stance=='hardline' else 1 if stance=='negotiate' and g in SUCCESS else 0)));changes.append({'target':country+' 태도','before':before,'after':f['attitude']})
        state,authority=apply_national(state,'황권',1 if g in SUCCESS else -1);changes.append(authority)
    from 전쟁준비보정 import award_from_event
    award_from_event(state,e,c,g)
    j={'id':e['id'],'field':e['field'],'choice':action['choice'],'reporter':c['proposer_name'],'grade':g,'interaction_type':e['interaction_type'],
       'player_die':roll,'die_sides':die_sides,'player_basic_bonuses':basic,'player_bonus_sum':bonus,'difficulty_adjustment':difficulty,'player_final':final,
       'opponents':opponents,'excluded_bonuses':excluded,'changes':changes,'sovereign_explicit':bool(action.get('sovereign')),
       'input_signature':digest(action),'office_display_at_turn':people[c['proposer_name']]['office_display'],'speech':f"폐하, {c['title']} 안의 처리 경과를 보고드립니다.",
       'cash_change':{'before':initial_cash,'after':state['national']['현금']},'reserve_change':{'before':initial_reserve,'after':state['reserve']['score']}}
    if is_war(e):
        from 전훈평가 import from_judgment
        lessons=from_judgment(state,e,j)
        if lessons:j['war_lessons_entry']=lessons
        from 전쟁손실 import active as tactical_losses_active
        j.update(event_kind='war',result_rule='war_stage_v3' if tactical_losses_active(state) else 'war_stage_v2',operation_modifier=operation)
    if die_sides==20:j['dc']=c['dc']
    if selected_opponent:j.update(opponent_die=selected_opponent['die'],opponent_basic_bonuses=selected_opponent['basic_bonuses'],opponent_bonus_sum=selected_opponent['bonus_sum'],opponent_final=selected_opponent['final'],comparison_opponent_number=selected_opponent['option_number'])
    if e['interaction_type']=='policy_competition' and g not in SUCCESS:j.update(adopted_choice=adopted,applied_grade=applied,player_loss_applied=not bool(frozen))
    if frozen:
        from 사건역량 import record
        j.update(capacity_rule_version=1,player_named_bonuses=named)
        recorded=record(state,e,adopted,g,action)
        if recorded:
            j['capacity_component_record']=recorded
            item=next(x for x in state['capacity_registry'] if x['keyword']==recorded['capacity'])
            count=item['component_count'] if g=='초성공' else item['negative_component_count']
            changes.append({'target':recorded['capacity']+(' 긍정 구성' if g=='초성공' else ' 부정 구성'),'before':count-1,'after':count})
    if not is_war(e) and (g in SUCCESS or e['interaction_type']=='policy_competition'):
        topic=e.get('topic_key',e['title'])
        if topic not in state['resolved_topics']:state['resolved_topics'].append(topic)
    return state,j

def sync_production(state):
    """구형 중복값을 참조형으로 전환. 생산 수치의 원본은 production뿐."""
    p=state['production']
    for project in state['projects']:
        if project['project_type']!='recurring_production':continue
        for key in ('phase','production_capacity_percent','annual_budget_share','baseline_output_per_cash','annual_cycle'):
            project.pop(key,None)
        project['production_group_id']='production'


def receive_equipment(state,quantities):
    m=state['military_inventory_report'];m['ground_equipment']['표준전차']+=quantities['tank']
    for key,name in [('fighter','전투기'),('bomber','폭격기')]:
        old_total=m['aircraft'][name];models=state.get('aircraft_operations',{}).get('models',{})
        if key in models:
            if sum(row['count'] for row in models[key].values())!=old_total:raise ValueError('항공기 구형/신형 합계와 보유량 불일치')
            model=state['production'].get('aircraft_model','legacy')
            if model not in models[key]:raise ValueError('생산 기종 프로필 미등록')
            models[key][model]['count']+=quantities[key]
        m['aircraft'][name]+=quantities[key]
    for key,field in [('destroyer','destroyers'),('cruiser','cruisers'),('battleship','battleships')]:m['navy']['holdings'][field]+=quantities[key]
    labels={'tank':'표준전차','fighter':'전투기','bomber':'폭격기','destroyer':'구축함','cruiser':'순양함','battleship':'전함'}
    m['last_deliveries']={'turn':state['period']['turn'],**{labels[k]:v for k,v in quantities.items()}}
    for key,count in [('tank',m['ground_equipment']['표준전차']),('fighter',m['aircraft']['전투기']),('bomber',m['aircraft']['폭격기'])]:
        unit=m['formation_units'][key];units,left=divmod(count,unit)
        m['formations'][key].update(units=units,assigned_equipment=units*unit,unassigned_equipment=left)

def automatic_settlements(state,draws):
    from 상시생산 import evaluate_annual_production,unified_annual_output,production_reward_sides,settle_production_scores
    from 전시인력 import quarter
    quarter(state)
    from 전훈평가 import process_due
    rows=process_due(state);period=state['period'];label=period_label(period);turn=period['turn'];q=period['quarter']
    if q==1:
        state,changes=apply_foreign_annual_growth(state)
        rows.append({'id':f'foreign-growth-{period["year"]}','kind':'foreign_growth','reporter':reporter(state,'외무대신'),'speech':'폐하, 각국의 지난 한 해 국력 변화를 정리하여 보고드립니다.','changes':changes})
    if q==2:
        cash=state['cash_system'];yearkey=f"{period['year']}Q2"
        if cash.get('last_income_period')!=yearkey:
            n=state['national'];income=2+min(6,n['산업·상업']//100)+min(3,n['농림수산']//100)+min(2,n['민심']//200)+cash['trade_adjustment']+cash['emergency_burden']+cash['recurring_income_total']
            before=n['현금'];n['현금']+=income;cash.update(last_income=income,last_income_period=yearkey)
            rows.append({'id':'income-'+yearkey,'kind':'periodic','reporter':reporter(state,'재정대신'),'speech':'폐하, 올해 세입을 국고에 반영했습니다.','changes':[{'target':'현금','before':before,'after':n['현금']}]})
        p=state['production']
        if p['paid'] and p['next_settlement']==label:
            j=evaluate_annual_production(state,draws.roll('production:'+yearkey,20));out=unified_annual_output(state,j['grade']);sides=production_reward_sides(state,j['grade'])
            value=draws.roll('production-score:'+yearkey,sides) if sides and any(out['quantities'].values()) else None
            state,changes=settle_production_scores(state,j['grade'],out['quantities'],value)
            j.update(id='production-'+yearkey,changes=changes,die_sides=20)
            receive_equipment(state,out['quantities']);p=state['production'];p['fractional_progress']=out['fractional_progress'];p['paid']=False;p['next_settlement']=f"{period['year']+1}년2분기"
            p.update(last_settlement=label,last_grade=j['grade'])
            rows.append({'id':'production-'+yearkey,'kind':'production','reporter':j['reporter'],'speech':'폐하, 올해 생산 장비를 인수했습니다.','quantities':out['quantities'],'changes':changes,'judgment':j,'effect_die':value})
        # 인수 후 다음주기 자금만 납부. 준비금/부채 자동사용 없음.
        if not p['paid'] and not p.get('stopped') and state['national']['현금']>=p['annual_budget']:
            state,cost=pay(state,p['annual_budget']);p=state['production'];p['paid']=True;p['next_settlement']=f"{period['year']+1}년2분기"
            p['cycle_start']=label
            rows.append({'id':'funding-'+yearkey,'kind':'periodic','reporter':reporter(state,'군부대신'),'speech':'폐하, 다음 연간 생산주기 자금을 투입했습니다.','changes':[{'target':'현금','before':cost['before'],'after':cost['after']}]})
        sync_production(state)
    due=[p['id'] for p in state['projects'] if p.get('due')==label and p['project_type'] not in ('recurring_production','war_campaign')]
    for ident in due:
        p=next(p for p in state['projects'] if p['id']==ident);training=p['project_type']=='recurring_training'
        basis=p['assessment']['basis'] if training else p['completion_automatic_bonus_basis'];basic=mechanical_basis(state,basis)
        named,excluded=named_bonuses(state,reuse(state,p));die=draws.roll('complete:'+ident+':'+label,20);total=die+sum(basic.values())+sum(named.values())
        dc=p['assessment']['dc'] if training else p['completion_base_dc']+p.get('completion_dc_adjustment',0);g=grade(total-dc)
        plan={'targets':[{'domain':'national','target':p['assessment']['effect_field']}]} if training else p['effect_plan']
        kind='immediate_free' if training else 'project_completion';duration=None if training else p['reward_duration_quarters']
        values=effect_raw(state,plan,g,kind,draws,'complete-effect:'+ident+':'+label,duration);state,changes=apply_effects(state,values)
        who=p.get('reporter') or reporter(state,'군부대신')
        j={'id':ident+':'+label,'interaction_type':'nonopposed','die_sides':20,'player_die':die,'player_basic_bonuses':basic,'player_bonus_sum':sum(basic.values())+sum(named.values()),'player_final':total,'dc':dc,'grade':g,'excluded_bonuses':excluded,'changes':changes}
        j['reporter']=who
        if training:
            p=next(p for p in state['projects'] if p['id']==ident);p['due']=f"{period['year']+1}년2분기";p['last_evaluation']={'turn':turn,'grade':g}
            rows.append({'id':ident+':'+label,'kind':'periodic','reporter':who,'speech':'폐하, 공군 정기교육 평가를 마쳤습니다.','changes':changes,'judgment':j})
        else:
            if g in SUCCESS:apply_public_updates(state,plan)
            record={'id':ident+':'+label,'kind':'completion','reporter':who,'project':p['name'],'grade':g,'speech':f"폐하, {p['name']} 사업의 검수 결과를 보고드립니다.",'status':'완료' if g in SUCCESS else '완료검증 실패·자동연장 없음','changes':changes,'judgment':j}
            rows.append(record)
            block=state['completed_project_records'][-1];block['projects'].append({'id':ident,'name':p['name'],'completion_turn':turn,'grade':g,'status':record['status']})
            state['projects']=[x for x in state['projects'] if x['id']!=ident]
    return state,rows

def cleanup_retention(state):
    policy=state['rules']['retention'];due=policy['next_cleanup']
    if state['period']['turn']<due['turn']:return
    year=state['period']['year'];cutoff=year-policy['years']
    def keep(block):return int(block['period_start'][:4])>=cutoff
    # 블록 경계만 확인하고 진행중/대기 사업과 원장은 삭제하지 않는다.
    for key in ['completed_project_records','processed_special_event_records']:
        state[key]=[x for x in state[key] if keep(x)]
        state[key].append({'period_start':f'{year}Q1','turn':state['period']['turn'],'projects' if key=='completed_project_records' else 'events':[]})
    kept=[];active=True
    for item in state['resolved_topics']:
        if isinstance(item,dict) and 'period_start' in item:active=keep(item)
        if active:kept.append(item)
    state['resolved_topics']=kept+[{'period_start':f'{year}Q1','turn':state['period']['turn']}]
    policy['last_cleanup']={'turn':state['period']['turn'],'period':f'{year}Q1'}
    policy['next_cleanup']={'turn':state['period']['turn']+40,'period':f'{year+10}Q1'}

def current_work_items(state):
    from 후방협공 import reserve_targets
    if state['period'].get('phase')=='사건 구성 중':
        for project in state['projects']:
            if project.get('project_type')=='war_campaign':reserve_targets(state,project)
    from 역사후보조회 import candidates
    p=state['period'];has_overseas=bool(state.get('manchurian_client_government239') or state.get('overseas_interests'))
    required=(['중'] if p['quarter']==3 else [])+['정','경','외','군']+(['해'] if p['quarter']==4 and has_overseas else [])
    wars=[]
    for project in state['projects']:
        if project.get('project_type')!='war_campaign' or project.get('status')!='진행 중':continue
        for f in project.get('fronts',[]):
            if len(f['completed_stages'])<len(f['stages']):wars.append({'field':f['label'],'front_id':f['id'],'war_project_id':project['id'],'stage_number':len(f['completed_stages'])+1})
    if wars:required=[field for field in required if field!='군']+[w['field'] for w in wars]
    return {'war_events':wars,'period':p,'required_fields':required,'history_candidates':candidates(p['year'],p['quarter']),
            'scheduled':[x for x in state.get('scheduled_events',[]) if x.get('turn',p['turn'])==p['turn']],
            'directives':state.get('next_turn_directives',[])}

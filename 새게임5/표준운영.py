"""새게임5 표준 처리. 모든 변경은 복사본에서 검증한 뒤 원자적으로 저장한다.

자동 역사 해석/대사 창작/전쟁 판정은 하지 않는다. 편성·서술·효과는 공개 전 입력한다.
"""
from __future__ import annotations
import argparse
import copy
from decimal import Decimal, localcontext
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import random
import tempfile
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent
GRADES = ('초실패','대실패','실패','성공','대성공','초성공')
SUCCESS = GRADES[3:]
PROJECT_TYPES = ('construction','objective')
CENTRAL = ('왕권','외교','육군','해군','공군')


def load(name):
    return json.loads((ROOT/name).read_text(encoding='utf-8'))


def dependency(name):
    spec=importlib.util.spec_from_file_location('new5_'+name,ROOT/(name+'.py'))
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


GROWTH=dependency('성장률계산')
FINANCE=dependency('정산계산')
LINKS=dependency('사건성장연결')
POLICY=load('운영표준.json')
SPECIAL=dependency('특별사건')
COST_POLICY=load('비용난이도기준.json')
COMPLETION_POLICY=load('장기완료규칙.json')
COMPLETION_DELAYS=COMPLETION_POLICY['failure_delays']
LOCAL=tuple(GROWTH.RULE['fields'])


def require(condition, message):
    if not condition:raise ValueError(message)


def num(value, nonnegative=False):
    d=GROWTH.number(value)
    require(not nonnegative or d>=0,'음수 불가')
    return d


def canonical(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),default=str)


def digest(value):return hashlib.sha256(canonical(value).encode()).hexdigest()


def period(state):
    n=state['quarter_index']
    return 1836+n//4,n%4+1


def totals(country):
    with localcontext() as ctx:
        ctx.prec=40
        return {field:sum((num(n['scores'][field],True) for n in country['nodes'].values()),Decimal(0)) for field in LOCAL}


def fresh_state(seed=None):
    settings=load('시작설정.json')
    domestic=load('1836거점추정.json')
    foreign=load('1836열강거점추정.json')
    central=load('1836외교군종추정.json')
    country_scores={c['country']:dict(c['scores'],공군=0) for c in central['countries']}
    country_scores['조선']['왕권']=settings['initial_political_structure']['royal_authority']
    countries={}
    for name,nodes in [('조선',domestic['nodes'])]+[(c['country'],c['nodes']) for c in foreign['countries']]:
        countries[name]={'nodes':{n['id']:{'id':n['id'],'name':n['name'],'scores':copy.deepcopy(n['scores'])} for n in nodes},'central':country_scores[name]}
    state={'schema_version':1,'revision':0,'quarter_index':0,'phase':'ready',
            'seed':seed or os.urandom(32).hex(),'countries':countries,
            'cash':settings['treasury']['initial_cash'],'reserve':None,
            'army':{'personnel':settings['military_initialization']['personnel'],'division_equivalents':6},
            'ships':settings['naval_classification']['initial_ship_counts'],
            'deployable_ships':settings['military_initialization']['deployable_ships'],
            'attitudes':copy.deepcopy(settings['diplomacy']['initial_attitudes']),
            'factions':copy.deepcopy(settings['initial_political_structure']['faction_scores']),
            'people':{p['id']:p for p in load('정부인물.json')['people']},
            'modifiers':copy.deepcopy(load('보정치.json')['items']),
            'aviation_introduced':False,'royal_used':False,
            'effects':[],'projects':{},'events':{},'schedule':[], 'history_review':[],
            'rotation':0,'settled':[],'growth_accrual':{},'growth_audit':[],
            'opportunities':[],'offered_opportunities':[],'selected_opportunities':[],
            'draws':{},'transactions':[],'settlements':[],'results':[],
            'quarter_opening':None,'started':False,'active_wars':[],
            'completion_rule_version':1,'central_growth_version':1,'central_growth_start':0,'central_opening':None,'central_growth_accrual':{},'central_growth_audit':[]}
    dependency('외국십년정산').activate(state,SimpleNamespace(**globals()))
    dependency('인구계산').initialize(state,domestic)
    dependency('인구계산').activate(state)
    dependency('육군훈련').activate(state)
    refresh_views(state)
    return state


def rebuild_field_capacities(s):
    catalog=LINKS.PERSON_FIELDS if dependency('인물분야').active(s) else LINKS.FIELDS
    capacities={country:{str(fid):{'name':field['name'],'positive':0,'negative':0,'total':0,'modifier_ids':[]} for fid,field in catalog.items()} for country in s['countries']}
    seen=set()
    for item in s['modifiers']:
        require(item['id'] not in seen,'역량 구성 보정ID 중복')
        seen.add(item['id'])
        row=capacities[item.get('country','조선')][str(item['field_id'])]
        value=item['modifier'];row['total']+=value
        row['positive']+=max(0,value);row['negative']+=min(0,value)
        row['modifier_ids'].append(item['id'])
    s['field_capacities']=capacities


def refresh_views(s):
    rebuild_field_capacities(s)
    s['national_totals']={name:totals(country) for name,country in s['countries'].items()}
    s.setdefault('finance_reference',{'gross':'13.95','upkeep':'4.15','net':'9.8','reference':'1836Q1 초기 참고'})


def valid_state(s):
    dependency('인물분야').validate(s)
    dependency('외교사건').validate(s)
    dependency('인구계산').validate(s)
    dependency('군사자산').validate_state(s)
    dependency('육군훈련').validate_state(s)
    dependency('군역시범').validate_state(s)
    require(type(s['quarter_index']) is int and s['quarter_index']>=0,'분기 오류')
    FINANCE.FACILITY.validate_registry(s.get('public_facilities',{}))
    dependency('교역시설재정').validate(s)
    require(s['phase'] in ('ready','open'),'단계 오류')
    floor=num(s.get('authorized_cash_floor',0))
    require(floor<=0 and num(s['cash'])>=floor,'승인된 음수현금 한도 초과')
    if floor<0:require(bool(s.get('policy_competition_overdrafts') or s.get('numbered_policy_overdrafts') or s.get('original_project_overdrafts') or s.get('automatic_cash_overdrafts')),'음수현금 사용자 승인 누락')
    reserved=dependency('장기착수').reserved(s,SimpleNamespace(**globals()))
    if reserved>0:
        credit=sum((num(p.get('reserved_cash',0)) for p in s['projects'].values() if p.get('status')=='awaiting_start' and p.get('automatic_deficit_authorized')),Decimal(0))
        require(reserved-credit==0 or num(s['cash'])>=reserved-credit,'착수 예약 재원 침해 금지')
    for country in s['countries'].values():
        for ident,node in country['nodes'].items():
            require(ident==node['id'] and set(node['scores'])==set(LOCAL),'거점/분야 오류')
            for v in node['scores'].values():num(v,True)
        for v in country['central'].values():num(v,True)
    require(all(0<=num(v)<=100 for v in s['attitudes'].values()),'태도 범위 오류')
    require(all(num(v)>=0 for v in s['factions'].values()),'파벌 음수')
    require(len(s['settled'])==len(set(s['settled'])),'정산ID 중복')
    require(set(s['national_totals'])==set(s['countries']),'국가 합계 누락')
    for name,country in s['countries'].items():
        require(all(num(s['national_totals'][name][f])==value for f,value in totals(country).items()),'거점/국가합계 불일치')
    if not s['aviation_introduced']:
        require(num(s['countries']['조선']['central']['공군'])==0,'도입 전 공군점수')
    if 'central_growth_version' in s:
        require(s['central_growth_version']==1,'중앙 성장 원장 버전 오류')
        require(type(s['central_growth_start']) is int and 0<=s['central_growth_start']<=s['quarter_index'],'중앙 성장 활성화 시점 오류')
        require(s['phase']!='open' or s.get('central_opening') is not None,'중앙 분기 시작점수 누락')
        for entry in s['central_growth_accrual'].values():
            num(entry['delta'])
            require(len(entry['quarters'])==len(set(entry['quarters'])),'중앙 성장 노출 중복')


def atomic(state, label, action):
    result=copy.deepcopy(state)
    with localcontext() as ctx:
        ctx.prec=40
        action(result)
        if label=='begin':result['report_phase']='turn_start'
        elif label.startswith(('resolve:','complete:')) or label=='close':result['report_phase']='judgment'
        refresh_views(result)
        valid_state(result)
    result['revision']+=1
    result['transactions'].append({'id':label,'quarter':state['quarter_index'],'revision':result['revision']})
    return result


def roll(s,key,sides):
    require(type(sides) is int and sides>0,'다이스 오류')
    if key in s['draws']:
        require(s['draws'][key]['sides']==sides,'저장 다이스 면수 변경 금지')
        return s['draws'][key]['value']
    rng=random.Random(digest([s['seed'],key,sides]))
    value=rng.randint(1,sides)
    s['draws'][key]={'sides':sides,'value':value}
    return value


def tier(value):
    value=num(value,True)
    return 0 if value<100 else 1 if value<150 else 2 if value<200 else int(value//100)+1


def band(value, rows):return next(b for low,b in reversed(rows) if num(value)>=low)


def grade(margin,opposed=True):
    a,b=POLICY['judgment']['opposed_thresholds' if opposed else 'completion_thresholds']
    return '초성공' if margin>=b else '대성공' if margin>=a else '성공' if margin>=0 else '실패' if margin>-a else '대실패' if margin>-b else '초실패'


def score(s,country,field):
    c=s['countries'][country]
    return totals(c)[field] if field in LOCAL else num(c['central'][field],True)


def opening(s):
    return {c:{i:copy.deepcopy(n['scores']) for i,n in v['nodes'].items()} for c,v in s['countries'].items()}


def active_rate(s,country,node,field,q):
    rate=num(GROWTH.RULE['base_annual_rate']) if country=='조선' else GROWTH.foreign_base_rate(country,field)
    seen=set()
    for e in s['effects']:
        if (e['country'],e['node_id'],e['field'])==(country,node,field) and e['start']<=q<e['end']:
            require(e['source_id'] not in seen,'동일 시설/정책 중복 효과')
            seen.add(e['source_id']);rate+=num(e['annual_pp'])/100
    require(rate>-1,'연간-100% 이하 처리 미정')
    return rate


def central_opening(s):
    return {c:copy.deepcopy(v['central']) for c,v in s['countries'].items()}


def central_active_rate(s,country,field,q):
    if country=='조선' and field=='왕권':return Decimal(0)
    if field=='공군':
        introduced=s['aviation_introduced'] if country=='조선' else s['countries'][country].get('aviation_introduced',False)
        if not introduced:return Decimal(0)
        require(country=='조선','외국 공군 최초 조직점수/도입 후 기준률 별도 확정 필요')
    rate=num(GROWTH.CENTRAL_RULE['domestic_base_annual_rate']) if country=='조선' else GROWTH.foreign_central_base_rate(country,field)
    seen=set()
    for effect in s['effects']:
        if effect.get('scope')=='central' and (effect['country'],effect['field'])==(country,field) and effect['start']<=q<effect['end']:
            require(effect['source_id'] not in seen,'동일 중앙 정책 중복 효과')
            seen.add(effect['source_id']);rate+=num(effect['annual_pp'])/100
    require(rate>-1,'중앙 연간-100% 이하 처리 미정')
    return rate


def accrue_central(s,q,year):
    require(s.get('central_growth_version')==1 and s.get('central_opening') is not None,'중앙 성장 활성화/분기 시작점수 누락')
    for country,scores in s['central_opening'].items():
        if country!='조선' and dependency('외국십년정산').active(s):continue
        require(set(scores)==set(s['countries'][country]['central']),'분기 중 중앙점수 신설은 초기값/시점 전용 처리 필요')
        for field,value in scores.items():
            rate=central_active_rate(s,country,field,q)
            token=canonical([year,country,field])
            entry=s['central_growth_accrual'].setdefault(token,{'quarters':[],'delta':Decimal(0)})
            require(q not in entry['quarters'],'중앙 성장 노출 중복')
            delta=num(value)*rate/4
            entry['delta']=num(entry['delta'])+delta;entry['quarters'].append(q)
            s['central_growth_audit'].append({'year':year,'quarter':q,'country':country,'field':field,'opening_score':value,'annual_rate':rate,'accrued':delta})


def growth_expected_quarters(s,country,year,*,central=False):
    """중간 등록 국가는 명시된 시작 분기 이후만 정산하며 실제 누락 검수는 유지한다."""
    start=s['countries'][country].get('growth_start_quarter',0)
    require(type(start) is int and 0<=start<=s['quarter_index'],'국가 성장 시작 분기 오류')
    start=max((year-1836)*4,start,s['central_growth_start'] if central else 0)
    return list(range(start,(year-1836+1)*4))


def settle_central(s,year,changes):
    require(s.get('central_growth_version')==1,'중앙 성장 활성화 필요')
    for country,c in s['countries'].items():
        if country!='조선' and dependency('외국십년정산').active(s):continue
        expected=growth_expected_quarters(s,country,year,central=True)
        if not expected:continue
        for field,value in c['central'].items():
            entry=s['central_growth_accrual'].get(canonical([year,country,field]))
            require(entry is not None and entry['quarters']==expected,'연간 중앙 성장 노출분 누락')
            before=num(value);delta=Decimal(0) if country=='조선' and field=='왕권' else num(entry['delta']);after=max(Decimal(0),before+delta)
            c['central'][field]=after
            changes.append({'scope':'central','country':country,'field':field,'before':before,'after':after,'delta':after-before,'raw_delta':delta})


def activate_central_growth(state):
    """기존 원장의 현재분기부터 활성화. 공개된 선택지·주사위·점수는 보존한다."""
    def action(s):
        require('central_growth_version' not in s,'이미 중앙 성장 활성화됨')
        s.update(central_growth_version=1,central_growth_start=s['quarter_index'],central_growth_accrual={},central_growth_audit=[],central_opening=central_opening(s) if s['phase']=='open' else None)
        for event in s['events'].values():
            if event['status']!='published':continue
            require(digest({k:v for k,v in event.items() if k not in ('status','disclosure_hash')})==event['disclosure_hash'],'기공개 사건 변조·활성화 중단')
            for c in event['choices']:
                require(all(t['scope']=='node' for t in c['growth_targets']),'기공개 중앙보상의 변경은 별도 승인/재공개 필요')
                validate_choice(s,c,event)
                require(canonical(disclose_choice(s,c))==canonical(c['disclosure']),'기공개 비용/효과 변경 금지')
                b=basis(s,c['basis'],event['field_ids'],person_id=c['proposer_id'],experience_field_ids=[c['component_spec']['field_id']])
                require(canonical(b)==canonical(event['bonuses'][str(c['number'])]),'기공개 보정 변경 금지')
            event['rules_hash']=rules_hash()
            event['disclosure_hash']=digest({k:v for k,v in event.items() if k not in ('status','disclosure_hash')})
        for project in s['projects'].values():
            if project['status']=='active':
                require(all(t['scope']=='node' for t in project['choice']['growth_targets']),'진행 중앙사업 별도 재검수 필요')
                project['rules_hash']=rules_hash()
    return atomic(state,'activate-central-growth',action)


def economy_stage(net):
    """초기 순수입5에서10 증가마다 최초 비용/성공보상에25%p 가산."""
    return max(0, int((num(net)-5)//10))


def economy_multiplier(choice):
    return num(choice.get('economy_multiplier', '1'), True)


def update_economy(s, net):
    current=s.setdefault('economy', {'stage':0,'pending_stage':0,'effective_quarter':0})
    stage=max(current['stage'], current['pending_stage'], economy_stage(net))
    current.update(pending_stage=stage, effective_quarter=s['quarter_index']+1)


def apply_cost_profile(c):
    profile=c.get('cost_profile')
    if profile:
        if c['mode']=='immediate':
            require(profile in COST_POLICY['immediate'], '즉시 비용유형 오류')
            row=COST_POLICY['immediate'][profile]
            c['cash_cost']=row['cash'];c['extra_burden']=row['burden']
            c['reward_kind']='무료즉시' if num(row['cash'])==0 else '유료즉시'
        else:
            require(profile in COST_POLICY['project'], '장기 사업규모 오류')
            row=COST_POLICY['project'][profile]
            c['project_spec']['cash']=copy.deepcopy(row['cash'])
            c['project_spec']['duration']=copy.deepcopy(row['duration'])
            c['cash_cost']=row['cash']['base'];c['reward_kind']='유료즉시'
    if c['mode']=='project':
        spec=c['project_spec']
        if 'completion_difficulty' in spec:
            require(spec['completion_difficulty'] in COST_POLICY['completion_dc'], '완료 난이도 오류')
            spec['completion_dc']=COST_POLICY['completion_dc'][spec['completion_difficulty']]


def price_choice(s, c):
    """入力 비용은1836기준. 공개 때 한 번 환산하고 이후 고정."""
    require('economy_multiplier' not in c, '이미 경제배율이 적용된 선택지·중복 환산 금지')
    stage=s.get('economy', {}).get('stage', 0)
    factor=Decimal(1)+Decimal('0.25')*stage
    c['economy_multiplier']=str(factor)
    c['base_cash_cost']=c['cash_cost']
    c['cash_cost']=num(c['cash_cost'])*factor
    if c['mode']=='project':
        for key in ('min','base','max'):
            c['project_spec']['cash'][key]=num(c['project_spec']['cash'][key])*factor


def begin_quarter(state):
    """Q1은 직전 연도 거점·중앙 성장, Q2는 조선 세입/평시비. 사건은 별도 명령으로 처리."""
    def action(s):
        require(s['phase']=='ready','이미 개시한 분기')
        require(not s['active_wars'],'활성 전쟁은 별도 전비/전투 표준 연결 필요·평시 완료 처리 금지')
        year,quarter=period(s);q=s['quarter_index']
        economy=s.get('economy')
        if economy and q>=economy['effective_quarter']:
            economy['stage']=max(economy['stage'], economy['pending_stage'])
        if quarter==1 and year>1836:
            key=f'growth:{year-1}'
            require(key not in s['settled'],'성장 중복 정산')
            changes=[]
            for country in s['countries']:
                if country!='조선' and dependency('외국십년정산').active(s):continue
                expected=growth_expected_quarters(s,country,year-1)
                if not expected:continue
                for ident,node in s['countries'][country]['nodes'].items():
                    for field in LOCAL:
                        token=canonical([year-1,country,ident,field])
                        entry=s['growth_accrual'].get(token)
                        require(entry is not None and entry['quarters']==expected,'연간 성장 노출분 누락')
                        before=num(node['scores'][field]);delta=num(entry['delta'])
                        after=max(Decimal(0),before+delta)
                        node['scores'][field]=after
                        changes.append({'country':country,'node_id':ident,'field':field,'before':before,'after':after,'delta':after-before,'raw_delta':delta})
            settle_central(s,year-1,changes)
            foreign_settled=dependency('외국십년정산').settle(s,year,changes,SimpleNamespace(**globals()))
            dependency('인구계산').settle(s,year-1)
            s['settled'].append(key)
            summary={}
            for change in changes:
                label=change['country']+' '+change['field']
                summary[label]=summary.get(label,Decimal(0))+num(change['delta'])
            s['settlements'].append({'id':key,'quarter':q,'kind':'growth','changes':changes,'summary':summary,'foreign_decennial':foreign_settled})
        if quarter==2:
            key=f'finance:{year}'
            require(key not in s['settled'],'재정 중복 정산')
            nodes=list(s['countries']['조선']['nodes'].values())
            fiscal=s.get('fiscal_policy',{})
            tax_engine=dependency('인구계산') if s.get('population_calculation') else FINANCE
            gross=tax_engine.annual_tax(s if s.get('population_calculation') else nodes,capacity_multiplier=fiscal.get('capacity_multiplier',1),base_multiplier=fiscal.get('base_multiplier',1))
            cost=FINANCE.annual_upkeep(s['army']['personnel'],s['ships'],totals(s['countries']['조선'])['행정'],civil_multiplier=fiscal.get('civil_multiplier',1),army_grades=dependency('육군훈련').totals(s['army']) if s['army'].get('training_version') else None)
            cost+=dependency('군사자산').aircraft_upkeep(s)
            facility=FINANCE.public_facility_settlement(s.get('public_facilities',{}),q)
            expanded=dependency('교역시설재정').settle(s,q,facility)
            facility=expanded['facility'];customs_income=expanded['customs_income']
            facility_income=facility['total'];net=gross+customs_income+facility_income-cost
            before=num(s['cash']);after=before+net
            require(after>=0,'평시비 현금 부족·정책결정 필요·자동차입 없음')
            s['cash']=after;s['settled'].append(key)
            update_economy(s, net)
            s['finance_reference']={'gross':gross,'public_facility_income':facility_income,'customs_income':customs_income,'upkeep':cost,'net':net,'reference':str(year)+'Q2'}
            s['settlements'].append({'id':key,'quarter':q,'kind':'finance','gross':gross,'public_facility_income':facility_income,'facility_settlement':facility,'customs_income':customs_income,'customs_settlement':expanded.get('customs_quarters',[]),'upkeep':cost,'before':before,'after':after})
        dependency('대학설립').settle(s,SimpleNamespace(**globals()))
        s.pop('report_result_ids',None)
        s['phase']='open';s['started']=True;s['royal_used']=False
        dependency('육군훈련').begin(s,SimpleNamespace(**globals()))
        finish_delayed_projects(s)
        dependency('장기착수').start_waiting(s,SimpleNamespace(**globals()))
        complete_due_projects(s)
        s['followup_review']=[copy.deepcopy(r) for r in s.get('followups',[]) if r.get('status')=='pending' and r.get('due',s['quarter_index'])<=s['quarter_index']]
        s['schedule']=[];s['history_review']=[];s['quarter_opening']=opening(s);s['central_opening']=central_opening(s)
        dependency('현금운영').begin_turn(s,SimpleNamespace(**globals()))
    return atomic(state,'begin',action)


def history_candidates(s):
    year,quarter=period(s)
    data=json.loads((ROOT.parent/'outputs/역사사건-1836Q1-1945Q4.json').read_text())
    row=next((r for r in data['quarters'] if r['year']==year and r['quarter']==quarter),None)
    require(row is not None,'사전 역사 후보 범위 밖·자동 보충 금지')
    ids=set(row['event_ids'])
    return [e for e in data['events'] if e['id'] in ids]


def plan_quarter(state,reviews):
    """역사 선행조건은 진행자가 근거와 함께 판정. 모든 후보 검토 없이는 일반사건으로 덮지 않는다."""
    def action(s):
        require(s['phase']=='open' and not s['schedule'],'분기 편성 단계 오류')
        candidates=history_candidates(s);lookup={r['history_id']:r for r in reviews}
        require(len(lookup)==len(reviews) and set(lookup)=={r['id'] for r in candidates},'해당 분기 역사 후보 검토 누락/중복')
        policy=copy.deepcopy(dependency('사건생성절차').OPPORTUNITY['schedule'])
        regional_limit=policy['regional'];central_limit=policy['central']
        domestic=s['countries']['조선']['nodes'];used=set();slots=[];central=0
        for event in sorted(candidates,key=lambda e:(e['priority'],e['id'])):
            r=lookup[event['id']]
            require(type(r['eligible']) is bool and bool(str(r.get('reason','')).strip()),'역사 조건 판정/근거 필요')
            record=copy.deepcopy(r)
            if not r['eligible']:record['decision']='선행조건 미충족·미편성'
            else:
                kind=r['slot'];node=r.get('node_id');fields=r['field_ids']
                require(kind in ('regional','central') and fields and all(type(i) is int and i in LINKS.ALL_FIELDS for i in fields),'역사 사건 슬롯/분야 오류')
                require(not(set(fields)&LINKS.AVIATION_FIELDS) or s['aviation_introduced'],'도입 전 항공 사건')
                if kind=='regional':require(node in domestic,'역사 사건 거점 미등록')
                overflow=central>=central_limit if kind=='central' else len(used)>=regional_limit or node in used
                if overflow:record['decision']='슬롯 초과·미편성·이월 없음'
                else:
                    if kind=='central':central+=1
                    else:used.add(node)
                    slots.append({'id':f'q{s["quarter_index"]}-slot-{len(slots)+1}','kind':kind,'node_id':node,'field_ids':fields,'history_id':event['id'],'history_title':event['title']})
                    record['decision']='우선 편성'
            s['history_review'].append(record)
        for request in s.get('player_event_requests',[]):
            if request.get('target_quarter')==s['quarter_index'] and request.get('central_field_ids'):
                require(central<central_limit,'역사 중앙사건 우선·플레이어 중앙요청 슬롯 초과')
                fields=request['central_field_ids']
                require(len(fields)==3 and len(set(fields))==3 and all(i in LINKS.ALL_FIELDS and (i not in LINKS.AVIATION_FIELDS or s['aviation_introduced']) for i in fields),'요청 중앙분야 오류')
                slots.append({'id':f'q{s["quarter_index"]}-requested-central-{central+1}','kind':'central','node_id':None,'field_ids':fields,'history_id':None,'player_request_id':request['id']})
                central+=1
        for request in s.get('player_event_requests',[]):
            if request.get('target_quarter')==s['quarter_index'] and request.get('regional_field_ids'):
                node=request.get('node_id');fields=request['regional_field_ids']
                require(node in domestic and node not in used and len(used)<regional_limit,'플레이어 지역요청과 역사/지역 슬롯 충돌')
                require(len(fields)==3 and len(set(fields))==3 and all(i in LINKS.ALL_FIELDS and (i not in LINKS.AVIATION_FIELDS or s['aviation_introduced']) for i in fields),'요청 지역분야 오류')
                slots.append({'id':f'q{s["quarter_index"]}-requested-regional-{len(used)+1}','kind':'regional','node_id':node,'field_ids':fields,'history_id':None,'player_request_id':request['id'],'requested_title':request['title']})
                used.add(node)
        order=list(domestic)
        while len(used)<regional_limit:
            node=order[s['rotation']%len(order)];s['rotation']=(s['rotation']+1)%len(order)
            if node in used:continue
            used.add(node);slots.append({'id':f'q{s["quarter_index"]}-slot-{len(slots)+1}','kind':'regional','node_id':node,'history_id':None,**dependency('사건생성절차').initial_slot(s['seed'],s['quarter_index'],f'q{s["quarter_index"]}-slot-{len(slots)+1}','regional',s['aviation_introduced'])})
        while central<central_limit:
            central+=1
            slots.append({'id':f'q{s["quarter_index"]}-slot-{len(slots)+1}','kind':'central','node_id':None,'history_id':None,**dependency('사건생성절차').initial_slot(s['seed'],s['quarter_index'],f'q{s["quarter_index"]}-slot-{len(slots)+1}','central',s['aviation_introduced'])})
        require(len(slots)==regional_limit+central_limit and sum(x['kind']=='central' for x in slots)==central_limit,'지역2+중앙2 편성 불일치')
        if dependency('인물분야').active(s):
            for slot in slots:
                if slot.get('generation_version')==2:slot['person_field_version']=2
        if not dependency('인물분야').active(s):
            for slot in slots:
                if slot.get('choice_opportunity_version')==2:slot['choice_opportunity_version']=1
        s['schedule_policy']=policy
        s['schedule']=SPECIAL.attach_slots(s,slots)
    return atomic(state,'plan',action)


def person(s,ident):
    require(ident in s['people'],'인물 미등록')
    p=s['people'][ident]
    if p['role']=='외국 인물':
        fields=dependency('인물분야');field=fields.BY_PERSON.get(ident)
        require(fields.active(s) and field is not None and fields.available(s,field,'central'),'비활성/접촉 미확정 외국 대표')
    else:
        field=dependency('인물분야').BY_PERSON.get(ident,{})
        aviation=field.get('requires_aviation') and s['aviation_introduced'] and bool(p.get('office'))
        require(p['active_at_start'] or aviation,'비활성 국내 인물')
    return p


def text(value):return isinstance(value,str) and bool(value.strip())


def basis(s,b,event_fields,*,person_id=None,faction_id=None,experience_field_ids=None,include_capacity=True):
    require(b['country'] in s['countries'],'판정 국가 미등록')
    fields=b['fields'];require(len(fields)==2 and len(set(fields))==2,'판정 국정은 서로 다른2분야')
    require(all(f in LOCAL+CENTRAL for f in fields),'판정 국정 분야 오류')
    require('공군' not in fields or s['aviation_introduced'],'도입 전 공군 판정 우회 금지')
    if dependency('인물분야').active(s):require(not b.get('attitude_countries'),'신규43분야는 태도를 판정보정으로 사용하지 않음')
    country=b['country'];parts={f'{country} {f}':tier(score(s,country,f)) for f in fields}
    if person_id:
        person(s,person_id)
        party=dependency('인물분야').proposer_faction(s,person_id)
        require(faction_id is None or faction_id==party,'인물과 지정 파벌 불일치')
        faction_id=party
    if faction_id is not None:
        require(country=='조선' and faction_id in s['factions'],'국내 파벌 보정 대상 오류')
        parts[faction_id]=band(s['factions'][faction_id],POLICY['judgment']['faction_bands'])
    supporters=b.get('supporting_factions',[])
    require(isinstance(supporters,list),'정치파벌 지지 목록 필요')
    seen_support=set()
    for support in supporters:
        party=support.get('faction')
        require(country=='조선' and party in s['factions'] and party!=faction_id and party not in seen_support,'지원 파벌 중복/기본 파벌 중복 금지')
        require(text(support.get('player_text')) and text(support.get('reason')) and support.get('policy_id')==b.get('policy_id') and text(b.get('policy_id')),'해당 선택지에 대한 사용자 명시 지지 요청 필요')
        leader=person(s,support.get('supporter_id'))
        require(leader['faction']==party,'지지 인물과 파벌 불일치')
        parts[party+' 지지']=band(s['factions'][party],POLICY['judgment']['faction_bands']);seen_support.add(party)
    attitudes=b.get('attitude_countries',[])
    require(len(attitudes)==len(set(attitudes)) and all(c in s['attitudes'] for c in attitudes),'태도 보정 미등록/중복')
    for c in attitudes:parts[c+' 태도']=band(s['attitudes'][c],POLICY['judgment']['attitude_bands'])
    if not include_capacity:
        return {'parts':parts,'excluded':[],'total':sum(parts.values()),
                'source_field_id':None,'automatic_modifier_ids':[],
                'applied_modifier_ids':[],'applied_capacity_field_ids':[]}
    source_fields=set(experience_field_ids if experience_field_ids is not None else [event_fields[0]])
    require(len(source_fields)==1 and source_fields<=set(event_fields),'판정 출처분야는 추출분야 중 하나')
    field=next(iter(source_fields))
    capacity=dependency('인물분야').capacity(s,country,field)
    parts[capacity['name']+' 역량']=capacity['total']
    automatic=set(capacity['modifier_ids'])
    require(not b.get('modifier_reviews'),'개별 보정 요청 경로 폐기·역량 단위로 재검수 필요')
    reviews=b.get('capacity_reviews',[])
    ids=[r['field_id'] for r in reviews]
    require(len(ids)==len(set(ids)),'명시 역량 중복 요청')
    requests={r['id']:r for r in s.get('capacity_requests',[])}
    applied_fields={field};excluded=[]
    for review in reviews:
        fid=review['field_id']
        require(fid in LINKS.ALL_FIELDS and type(review.get('applies')) is bool,'요청 역량/적용 여부 오류')
        request=requests.get(review.get('request_id'))
        require(request is not None and request['field_id']==fid and request['policy_id']==b.get('policy_id') and request['country']==country and text(request.get('player_text')),'추가 역량은 저장된 사용자 명시 요청 필요')
        require(text(review.get('reason')),'요청 역량 관련성 근거 필요')
        row=dependency('인물분야').capacity(s,country,fid)
        if fid==field:continue  # 기본 출처 역량은 추가 요청으로 다시 가산하지 않는다.
        if review['applies']:
            value=row['total']
            if dependency('인물분야').active(s) and field not in LINKS.PERSON_FIELDS:
                overlap=set(row['modifier_ids'])&automatic
                value-=sum(m['modifier'] for m in s['modifiers'] if m['id'] in overlap)
            parts[row['name']+' 역량']=parts.get(row['name']+' 역량',0)+value
            applied_fields.add(fid)
        else:excluded.append(row['name']+' 역량: '+review['reason'])
    return {'parts':parts,'excluded':excluded,'total':sum(parts.values()),
            'source_field_id':field,'automatic_modifier_ids':sorted(automatic),
            'applied_modifier_ids':sorted(automatic),'applied_capacity_field_ids':sorted(applied_fields)}



def actual_faction_transfer(s,event,choice,outcome,changes):
    if s['people'][choice['proposer_id']]['role']=='외국 인물':return
    """국내 실제대항은 선택안 제안자와 상대 파벌 사이에 한 번 이전한다."""
    opponent=event['opponent']
    if opponent.get('country'):return
    transfer=event.get('faction_transfer')
    political_review=event.get('political_alignment_review') if dependency('정치사건').political_opposition(event) else None
    if political_review is not None and political_review.get('transfer_faction') is None:return
    ours=transfer['ours'] if transfer else person(s,choice['proposer_id'])['faction']
    other=transfer['other'] if transfer else political_review['transfer_faction'] if political_review is not None else opponent.get('faction')
    require(ours in s['factions'] and other in s['factions'],'실제대항 파벌 이전 대상 필요')
    if ours==other:return
    sides=3 if outcome in ('초성공','초실패') else 2 if outcome in ('대성공','대실패') else 1
    amount=roll(s,event['id']+':faction',sides)*dependency('효과선정').faction_multiplier(event,choice)
    donor,receiver=(other,ours) if outcome in SUCCESS else (ours,other)
    amount=min(num(s['factions'][donor]),num(amount))
    before={donor:num(s['factions'][donor]),receiver:num(s['factions'][receiver])}
    s['factions'][donor]=before[donor]-amount;s['factions'][receiver]=before[receiver]+amount
    changes.append({'label':'파벌 이전','from':donor,'to':receiver,'amount':amount,'faction_before':before,'faction_after':{donor:s['factions'][donor],receiver:s['factions'][receiver]}})


def request_modifier(state, request):
    """추가 요청은 역량 단위로 등록하며 개별 보정ID는 받지 않는다."""
    def action(s):
        require(s['phase']=='open','열린 분기에서만 추가 역량 요청')
        require(all(text(request.get(k)) for k in ('id','policy_id','country','player_text')),'요청ID/정책ID/국가/사용자 원문 필요')
        require('modifier_id' not in request and request.get('field_id') in LINKS.ALL_FIELDS,'개별 보정ID 금지·현재 분야 field_id 필요')
        require(request['country'] in s['field_capacities'],'요청 국가 미등록')
        requests=s.setdefault('capacity_requests',[])
        require(not any(r['id']==request['id'] for r in requests),'요청ID 중복')
        require(not any(c['policy_id']==request['policy_id'] for event in s['events'].values() for c in event['choices']),'공개된 선택지는 별도 재검수 필요')
        requests.append(dict(copy.deepcopy(request),quarter=s['quarter_index']))
    return atomic(state,'player-capacity-request:'+request['id'],action)



def target(s,t):
    country=t['country'];require(country in s['countries'],'성과 국가 미등록')
    if t['scope']=='node':require(t['node_id'] in s['countries'][country]['nodes'],'성과 거점 미등록')
    else:
        require(t['score'] in s['countries'][country]['central'],'중앙점수 미등록')
        if t['score']=='공군':
            require(s['aviation_introduced'] if country=='조선' else s['countries'][country].get('aviation_introduced',False),'도입 전 공군 성장/변경 금지')
            require(num(s['countries'][country]['central']['공군'])>0,'공군 최초 조직점수 별도 확정 필요')


def validate_direct(s,e):
    require(text(e.get('reason')),'직접 효과 근거 누락')
    if e['kind']=='population_inflow':
        require(e.get('country')=='조선' and e.get('node_id') in s['countries']['조선']['nodes'],'인구 정착 대상 오류')
        require(type(e.get('delta')) is int and e['delta']>0,'외부 유입 인구는 양의 정수')
        require(text(e.get('inflow_id')) and text(e.get('source_basis')) and text(e.get('settlement_basis')),'유입 식별자·외부 출처·정착 근거 필요')
        require(text(e.get('source_country')) and e['source_country']!='조선','국내 이동은 인구 보상에서 제외')
        return
    if e['kind']=='register_attitude':
        dependency('외교협력').validate_initial_attitude(s,e,SimpleNamespace(**globals()));return
    if e['kind']=='retire_negative_modifier':
        ident=e.get('modifier_id')
        item=next((m for m in s['modifiers'] if m['id']==ident),None)
        retired=next((r['item'] for r in s.get('retired_modifiers',[]) if r['item']['id']==ident),None)
        require(item is not None or retired is not None,'해소할 부정 역량 구성 미등록')
        require(num((item or retired)['modifier'])<0,'긍정 역량 구성 해소 금지')
        require(num(e.get('delta',0))==0,'부정 역량 해소로 임의 현금/국정 추가 금지')
        return
    if e['kind']=='dismissal':
        target_person=person(s,e.get('person_id'))
        require(target_person.get('office')==e.get('office') and text(e.get('office')),'파직 대상 현직 불일치')
        require(num(e.get('delta',0))==0,'파직에 임의 국정점수 직접 가산 금지')
        return
    if e['kind']=='investigation_unit':
        require(text(e.get('unit_id')) and text(e.get('name')) and text(e.get('mandate')),'조사단 식별자/이름/권한 필요')
        require(e.get('head_id') in s['people'] and e.get('local_investigator_id') in s['people'],'조사단 담당 인물 미등록')
        require(num(e.get('delta',0))==0,'조사단 설치는 국정/역량 직접 가산 아님')
        return
    if e['kind']=='finance_rule':
        require(e.get('parameter') in ('capacity_multiplier','base_multiplier','civil_multiplier'),'재정계수 항목 오류')
        value=num(e['value'])
        require((Decimal('0.9')<=value<=1) if e['parameter']=='civil_multiplier' else (1<=value<=Decimal('1.1')),'재정계수 공개범위 오류')
        require(num(e['delta'])==0,'재정계수 변경으로 현금 즉시 지급 금지')
        return
    require(e['kind'] in ('cash','attitude','score'),'미지원 직접효과·군사물량은 별도 승인 처리 필요')
    num(e['delta'])
    if e['kind']=='attitude':require(e['country'] in s['attitudes'],'미수교국 태도는 관계 생성 절차 필요')
    if e['kind']=='score':
        target(s,e)
        require(e['score'] in LOCAL+CENTRAL,'직접 점수 분야 오류')
        if e['scope']=='central':require(e.get('physical_change') is True,'중앙 직접증감은 실제 조직기반 변화만 허용')
        require(num(e['delta'])<=0 or e.get('physical_change') is True,'일반 개발은 성장률로 지급·직접 증가에는 기반변화 명시 필요')
        if e['score']=='공군':require(s['aviation_introduced'],'도입 전 공군 직접 증가 금지')


def validate_choice(s,c,event):
    dependency('외교협력').prepare_choice(s,c,event,SimpleNamespace(**globals()))
    initial_effects=[x for table in [c['effects_by_grade'],c.get('project_spec',{}).get('completion_effects_by_grade',{})] for rows in table.values() for x in rows if x.get('kind')=='register_attitude']
    if initial_effects:require(any(slot['id']==event['slot_id'] and slot['kind']=='special' for slot in s['schedule']),'최초 외교태도는 특별사건에서만 확정')
    dependency('효과선정').validate_choice(c,event)
    dependency('군사자산').validate(s,c,SimpleNamespace(**globals()))
    dependency('육군훈련').validate(s,c,SimpleNamespace(**globals()))
    dependency('군역시범').validate_choice(s,c)
    dependency('대학설립').validate(s,c,SimpleNamespace(**globals()))
    p=person(s,c['proposer_id'])
    require(text(c.get('policy_id')),'정책/시설 고유ID 누락')
    comp=c['component_spec']
    dependency('보정분류').category(comp,True);dependency('보정분류').category(comp,False)
    require(c['basis'].get('policy_id',c['policy_id'])==c['policy_id'],'판정 선택지정책ID 불일치')
    c['basis']['policy_id']=c['policy_id']
    if c['mode']=='project':require('completion_basis' not in c['project_spec'],'완료판정 국정/파벌/태도/기타 보정 입력 금지·출처 분야 역량만 자동 합산')
    if 'action_field_id' in c:require(c['action_field_id']==comp['field_id'],'선택지 출처분야와 경험 귀속 불일치')
    require(comp['field_id'] in event['field_ids'] and all(text(comp.get(k)) for k in ('success_name','failure_name')),'초등급 보정치 귀속/내용 누락')
    require(all(text(c.get(k)) for k in ('title','speech','expected_effect')),'선택지 제목/대사/예상효과 누락')
    require(c['mode'] in ('immediate','project'),'즉시/장기 구분 필요')
    require(c['reward_kind'] in ('무료즉시','유료즉시'),'기본 무료/유료 구분 필요')
    require(c['basis']['country']=='조선','국내 선택지는 조선 국정 합계로 판정')
    cash=num(c['cash_cost'],True)
    require(c['reward_kind']!='무료즉시' or cash==0,'무료안 기본 현금비용 오류')
    require(str(c['extra_burden']) in GROWTH.RULE['reward_policy']['extra_burden_multipliers'],'추가희생 배율 오류')
    require(text(c['burden_reason']),'추가희생/비중복 검토 근거 필요')
    require(set(c['effects_by_grade'])==set(GRADES),'6등급 효과표 누락')
    for effects in c['effects_by_grade'].values():
        require(isinstance(effects,list),'등급별 효과는 목록')
        for e in effects:
            if e['kind']=='register_attitude':require(any(slot['id']==event['slot_id'] and slot['kind']=='special' for slot in s['schedule']),'최초 외교태도는 특별사건에서만 확정')
            validate_direct(s,e)
    require(set(c['execution_by_grade'])==set(GRADES),'등급별 집행 여부 누락')
    require(all(v in ('choice','none','winner') for v in c['execution_by_grade'].values()),'집행 방식 오류')
    if event['type']=='policy_competition':
        if event.get('numbered_policy') and c['number']==1:
            require('winner' not in c['execution_by_grade'].values(),'비대항은 상대안 집행 없음')
        else:require(all(c['execution_by_grade'][g]=='winner' for g in GRADES[:3]),'대항 패배는 1번 안 집행')
    else:require('winner' not in c['execution_by_grade'].values(),'실제대항은 국내 상대안 자동 채택 없음')
    income=c.get('project_spec',{}).get('public_facility')
    if income and s.get('trade_facility_finance'):
        dependency('교역시설재정').facility_baseline(s,{'name':income['name'],'net_yield_rate':income.get('net_yield_rate',FINANCE.FACILITY.RULE['default_net_yield_rate'])},income.get('usage_basis'))
    dependency('성장보상배분').validate(s,c,publication=True)
    checked=LINKS.validate_growth_targets(event['field_ids'],c['growth_targets'],aviation_introduced=s['aviation_introduced'])
    for t in checked:target(s,t)
    if c['mode']=='project':
        spec=c['project_spec']
        if 'completion_capacity' in spec:
            validate_completion_capacity(spec['completion_capacity'])
        if 'facility_capacity' in spec:
            item=spec['facility_capacity']
            require(item['field_id'] not in LINKS.AVIATION_FIELDS or s['aviation_introduced'],'도입 전 항공 시설 역량 금지')
            require(item['field_name']==LINKS.ALL_FIELDS[item['field_id']]['name'],'시설 역량 분야명 불일치')
        if 'public_facility' in spec:
            require(spec.get('project_type')=='construction','목표형은 시설 수익 등록 불가')
            FINANCE.FACILITY.validate_spec(spec['public_facility'])
            spec['public_facility'].setdefault('net_yield_rate',FINANCE.FACILITY.RULE['default_net_yield_rate'])
        require(spec.get('project_type') in PROJECT_TYPES,'장기는 construction(구축형)/objective(목표형)를 공개 전에 지정해야 함')
        if spec['project_type']=='construction':
            require(all(e['kind'] not in ('cash','attitude','register_attitude') for e in spec['completion_effects_by_grade']['성공']),'구축형 준공 효과에 현금/태도 보상·추가비용 금지')
        for k in ('cash','duration'):
            require(set(spec[k])=={'min','base','max'},'장기 최소/기본/최대 누락')
            lo,base,hi=[num(spec[k][x],True) for x in ('min','base','max')]
            require(lo<=base<=hi,'장기 비용/기간 범위 오류')
            if k=='duration':require(lo>=1 and all(num(spec[k][x])==int(num(spec[k][x])) for x in ('min','base','max')),'장기 기간은 양의 정수')
        require(cash==num(spec['cash']['base']),'기본 장기비와 선택지 비용 불일치')
        if not dependency('상대판정').active(s):require(type(spec['completion_dc']) is int and spec['completion_dc']>=0,'완료DC 누락')
        else:spec.setdefault('completion_dc',0)  # 구형 비용/저장 스키마 호환값; 판정에는 사용하지 않음
        require(spec['completion_field_ids'],'완료 보정귀속분야 필요')
        require(all(i in LINKS.ALL_FIELDS for i in spec['completion_field_ids']),'완료 사건 분야 오류')
        require(set(spec['completion_effects_by_grade'])==set(GRADES) and set(spec['result_speech'])==set(GRADES),'완료 등급별 효과/대사 누락')
        for effects in spec['completion_effects_by_grade'].values():
            for e in effects:validate_direct(s,e)
        completion_basis(s,c)
    return p



def direct_description(s,e):
    if e['kind']=='population_inflow':return s['countries']['조선']['nodes'][e['node_id']]['name']+' 외부 인구 유입·정착 +'+str(e['delta'])+'명 ('+e['source_basis']+')'
    if e['kind']=='register_attitude':return dependency('외교협력').initial_disclosure(e)
    if e['kind']=='retire_negative_modifier':return '부정 역량 구성 해소: '+e['modifier_id']+' (성공 이상에만 제거·과거 판정 유지; '+e['reason']+')'
    if e['kind']=='dismissal':return s['people'][e['person_id']]['name']+' '+e['office']+' 파직·관인 회수·업무 인계'
    if e['kind']=='investigation_unit':return e['name']+' 설치 · '+e['mandate']
    if e['kind']=='finance_rule':return e['parameter']+' = '+str(e['value'])+' (매년Q2부터 정산·동일계수 중복누적없음; '+e['reason']+')'
    if e['kind']=='cash':label='현금'
    elif e['kind']=='attitude':label=e['country']+' 태도'
    else:
        location=s['countries'][e['country']]['nodes'][e['node_id']]['name'] if e['scope']=='node' else '중앙'
        label=e['country']+' '+location+' '+e['score']
    return label+' '+GROWTH.format_score(e['delta'],change=True)+' ('+e['reason']+')'


def disclose_choice(s,c):
    n=participants(c);rows=[]
    for outcome in GRADES:
        if c['mode']=='project':
            cost,duration=project_terms(c,outcome)
            base_duration=int(num(c['project_spec']['duration']['base']))
            kind='장기1~3' if base_duration<=3 else '장기4~6' if base_duration<=6 else '장기7이상'
        else:cost=num(c['cash_cost'])*n;duration=0;kind=c['reward_kind']
        kinds={kind}
        if c['mode']=='project':
            spans=[project_reward_duration(c,g) for g in GRADES if c['execution_by_grade'][g]!='none']
            kinds={'장기1~3' if d<=3 else '장기4~6' if d<=6 else '장기7이상' for d in spans} or {kind}
        bounds=[]
        for possible in kinds:
            reward=GROWTH.RULE['reward_multipliers'][possible]
            low=num(reward['base'])+(num(reward['step']) if reward['die'] else 0)
            high=num(reward['base'])+num(reward['step'])*reward['die']
            bounds.append((low,high))
        growth_grade,growth_sign=dependency('효과선정').completion_growth(c,outcome)
        if growth_grade in SUCCESS:
            lo=min(x for x,y in bounds)*num(c['extra_burden'])*economy_multiplier(c);hi=max(y for x,y in bounds)*num(c['extra_burden'])*economy_multiplier(c)
        else:lo=hi=GROWTH.reward_multiplier(growth_grade,kind)
        growth=[]
        allocated_targets=dependency('성장보상배분').targets(s,c)
        for target_index,t in enumerate(allocated_targets):
            value=num(GROWTH.CENTRAL_RULE['grade_annual_pp'][growth_grade] if t['scope']=='central' else GROWTH.RULE['fields'][t['score']][growth_grade])
            if c['mode']=='project' and c['project_spec'].get('project_type')=='construction' and outcome not in SUCCESS:value=Decimal(0)
            value*=dependency('과업보상').multiplier(c)
            low,high=sorted((value*lo*growth_sign,value*hi*growth_sign))
            if c.get('growth_distribution'):
                low,high=sorted((dependency('성장보상배분').amounts(low,len(allocated_targets))[target_index],dependency('성장보상배분').amounts(high,len(allocated_targets))[target_index]))
            node='중앙' if t['scope']=='central' else s['countries'][t['country']]['nodes'][t['node_id']]['name']
            growth.append(t['country']+' '+node+' '+t['score']+' '+GROWTH.format_score(low,change=True)+(('~'+GROWTH.format_score(high,change=True)) if low!=high else '')+'%p')
        if c['mode']=='project':
            # 착수등급과 완료등급은 별도 판정. 완료성과 행은 완료등급 기준으로 공개한다.
            direct=c['project_spec']['completion_effects_by_grade'][outcome]
            if c['project_spec'].get('project_type')=='construction' and outcome not in SUCCESS:direct=[]
        else:direct=c['effects_by_grade'][outcome]
        agreed_description=dependency('합의정치이전').grade_description(c,outcome) if c.get('agreed_political_reward') else None
        if c['execution_by_grade'][outcome]=='none':cost=Decimal(0);duration=0
        if c.get('cooperation_frozen'):
            title=c['cooperation_frozen']['record']['name']
            relation_text=('완료 성공 이상이면 협력 성립: ' if outcome in SUCCESS else '완료 실패 시 협력 미성립: ')+title if c['mode']=='project' else (('성공 이상이면 협력 성립: ' if outcome in SUCCESS else '실패 시 협력 미성립: ') if c['cooperation_frozen'].get('success_only') else '실제 집행안 기준 협력 성립: ')+title
        else:relation_text=None
        rows.append({'grade':outcome,'growth':growth,'direct':[direct_description(s,e) for e in direct]+([agreed_description] if agreed_description else [])+([relation_text] if relation_text else [])+(['통보 집행 저지' if c['withdrawal_reward_profile']['grades'][outcome]['relation_result']=='prevent_notice' else '사전 공개한 통보대로 실행'] if c.get('withdrawal_reward_profile') else []),
                     'start_direct':[direct_description(s,e) for e in c['effects_by_grade'][outcome]]+(['협력 약속만 등록·완료 전 미성립'] if c.get('cooperation_frozen') else []) if c['mode']=='project' else [],
                     'execution':c['execution_by_grade'][outcome], 'cash':cost,'duration':duration})
    return {'participant_count':n,'rows':rows,'burden_reason':c['burden_reason']+' · 경제단계 비용/성공보상 ×'+str(economy_multiplier(c))+' · 판정추가예산 +1당 현금 '+str(economy_multiplier(c)),
            'targets':[t['country']+' '+(s['countries'][t['country']]['nodes'][t['node_id']]['name'] if t['scope']=='node' else '중앙')+' '+t['score']+' ('+t['reason']+')' for t in c['growth_targets']]+([dependency('외교협력').disclosure(c['cooperation_frozen'])] if c.get('cooperation_frozen') else [])}

def prepare_free_action(state,event):
    """선택지 없는 최초 공개. 유형과 실제 상대를 고정한다."""
    event=copy.deepcopy(event)
    planned=next((r for r in state['schedule'] if r['id']==event['slot_id']),None)
    politics=dependency('정치사건')
    political=planned is not None and politics.is_political(planned)
    diplomatic=planned is not None and dependency('외교사건').is_free_action(planned)
    if diplomatic:event=dependency('외교사건').hydrate_free_action(event,planned)
    if political:event=politics.hydrate(event,planned,SimpleNamespace(**globals()))
    def action(s):
        require(s['phase']=='open','열린 분기에서만 초안 작성 가능')
        if event.get('replace_published_event'):
            prior=s['events'].get(event['id'])
            require(prior is not None and prior['status']=='published' and prior['quarter']==s['quarter_index'] and prior['slot_id']==event['slot_id'] and text(event.get('migration_player_text')),'기공개 자유행동 전환은 현재 미판정 사건과 사용자 명시 지시 필요')
            require(prior['type']==event['type'] and prior['field_ids']==event['field_ids'],'전환 전 유형·분야 보존 필요')
            require(not any(x.get('id')==event['id'] for x in s['results']),'이미 판정한 사건 전환 금지')
            s.setdefault('free_action_migrations',[]).append({'previous':copy.deepcopy(prior),'player_text':event['migration_player_text'],'type':event['type']})
            del s['events'][event['id']]
            slot=next(r for r in s['schedule'] if r['id']==event['slot_id'])
            slot['free_action_conversion']={'source_event':prior['id'],'player_text':event['migration_player_text']}
        if event.get('replace_typed_draft'):
            prior=next((d for d in s.get('event_drafts',[]) if d['id']==event['id']),None)
            require(prior is not None and prior.get('type') in ('policy_competition','actual_opposition') and not prior.get('choices') and prior['slot_id']==event['slot_id'] and prior['quarter']==s['quarter_index'] and text(event.get('migration_player_text')),'유형 전환은 현재 미등록·선택지 없는 자유행동과 사용자 명시 지시 필요')
            s.setdefault('free_action_migrations',[]).append({'previous':copy.deepcopy(prior),'player_text':event['migration_player_text'],'type':event['type']})
            s['event_drafts'].remove(prior)
        if event.get('replace_untyped_draft'):
            prior=next((d for d in s.get('event_drafts',[]) if d['id']==event['id']),None)
            require(prior is not None and not prior.get('type') and not prior.get('choices') and prior['slot_id']==event['slot_id'] and text(event.get('migration_player_text')),'유형 미확정·선택지 없는 기존 초안과 명시 요청만 이관 가능')
            s.setdefault('free_action_migrations',[]).append({'previous':copy.deepcopy(prior),'player_text':event['migration_player_text'],'type':event['type']})
            s['event_drafts'].remove(prior)
        require(event['id'] not in s['events'] and not any(d['id']==event['id'] for d in s.get('event_drafts',[])),'초안/사건ID 중복')
        slot=next((r for r in s['schedule'] if r['id']==event['slot_id']),None)
        require(slot is not None and (slot.get('kind')=='special' or political or diplomatic or slot.get('free_action_conversion')),'자유행동 특별 슬롯 또는 추첨된 정치 슬롯 필요')
        require(not any(d['slot_id']==slot['id'] for d in s.get('event_drafts',[])) and not any(e['slot_id']==slot['id'] for e in s['events'].values()),'기존 초안/사건 덮어쓰기 금지')
        require(event.get('type') in ('policy_competition','actual_opposition'),'생성 유형 확정 필요')
        require(event.get('choices',[])==[],'최초 공개는 선택지 없음')
        require(event.get('field_ids')==slot['field_ids'],'슬롯 분야 불일치')
        require(all(text(event.get(k)) for k in ('id','title','speech','type_reason')),'초안 제목·대사·유형 근거 필요')
        person(s,event['reporter_id'])
        if diplomatic:
            require(event.get('opponent',{}).get('country')==slot['diplomacy_selection']['country'],'추첨 상대국 보존 필요')
        dependency('사건유형검수').validate_event(event)
        dependency('정치사건').validate_alignment(s,event,SimpleNamespace(**globals()))
        if event['type']=='actual_opposition':
            require(text(event['opponent'].get('bonus_text')),'상대 보정 공개 문구 필요')
            opponent=event['opponent']
            require(opponent['basis']['country']==(opponent.get('country') or '조선'),'상대 국가 불일치')
            if not opponent.get('country'):
                require(opponent.get('faction') in s['factions'] and text(opponent.get('faction_basis_reason')),'상대 파벌과 근거 필요')
            bonus=basis(s,opponent['basis'],event['field_ids'],faction_id=opponent.get('faction'),include_capacity=False)
        else:require(not event.get('opponent'),'정책경쟁형에 실제 상대 금지')
        draft=copy.deepcopy(event)
        draft.update(quarter=s['quarter_index'],free_action=True,free_action_version=2,choices=[],status='awaiting_player_free_action')
        draft['free_action_origin']={'type':draft['type'],'opponent':copy.deepcopy(draft.get('opponent'))}
        if draft['type']=='actual_opposition':draft['free_action_origin']['opponent_bonus']=bonus
        if political:
            dependency('대사검수').validate_text(draft['speech'])
            if draft['type']=='actual_opposition':
                opponent=draft['opponent']
                require(any(a['actor']==opponent['name'] and a['action']==opponent['action'] for a in draft['stakeholder_review']),'고정 상대 행동 변경 금지')
                require(not opponent.get('country'),'국내 정치 사건의 상대는 국내 세력')
                module=dependency('통합판정');module.level(opponent['requirement'])
                fields=opponent.get('capacity_field_ids')
                require(isinstance(fields,list) and len(fields)==len(set(fields)),'상대 전문 역량 목록 명시·중복 금지')
                for fid in fields:
                    row=dependency('인물분야').capacity(s,'조선',fid)
                    bonus['parts'][row['name']+' 역량']=row['total']
                bonus['total']=sum(bonus['parts'].values())
                opponent['relative_power']=module.power(s,opponent['basis'],bonus,slot.get('node_id'),SimpleNamespace(**globals()))
                draft['free_action_origin'].update(opponent=copy.deepcopy(opponent),opponent_bonus=copy.deepcopy(bonus))
            politics.register_issue(s,draft,SimpleNamespace(**globals()))
        s.setdefault('event_drafts',[]).append(draft)
    return atomic(state,'prepare-free-action:'+event['id'],action)


def review_free_action_origin(state,event):
    prior=next((d for d in state.get('event_drafts',[]) if d['slot_id']==event['slot_id'] and d.get('free_action_version')==2),None)
    if not prior and event.get('free_action_version')!=2:return
    require(prior is not None,'새 자유행동은 최초 초안 생성 필요')
    require(event.get('free_action') is True and event.get('free_action_version')==2,'자유행동 버전 유지 필요')
    origin=prior['free_action_origin']
    require(event['type']==origin['type'] and event.get('opponent')==origin['opponent'],'생성 당시 유형·상대 변경 금지')
    require([c['number'] for c in event['choices']]==[1],'새 자유행동은 완성된 단일1번 필요')
    event['free_action_origin']=copy.deepcopy(origin)
    if prior.get('political_event_version'):
        event['political_issue_id']=prior['political_issue_id']
    if prior.get('political_alignment_review'):
        require('political_alignment_review' not in event or event['political_alignment_review']==prior['political_alignment_review'],'정치 대립·이전 근거 변경 금지')
        event['political_alignment_review']=copy.deepcopy(prior['political_alignment_review'])


def defer_free_action(state,payload):
    def action(s):
        require(s['phase']=='open','열린 분기에서만 이월/취소 가능')
        require(text(payload.get('player_text')),'보류·이월·취소 사용자 지시 원문 필요')
        draft=next((d for d in s.get('event_drafts',[]) if d['id']==payload['id']),None)
        require(draft is not None and draft['quarter']==s['quarter_index'],'현재 미등록 초안만 보류/취소 가능')
        slot=next(r for r in s['schedule'] if r['id']==draft['slot_id'])
        require(slot.get('kind')=='special','특별사건만 이월/취소 가능')
        request=next(r for r in s['special_events'] if r['id']==slot['special_request_id'])
        target=payload.get('target_quarter')
        require(payload.get('action') in ('defer','cancel'),'이월(defer) 또는 취소(cancel) 필요')
        if payload['action']=='defer':
            require(type(target) is int and target>s['quarter_index'],'명시한 미래 이월 분기 필요')
        s.setdefault('free_action_dispositions',[]).append({'quarter':s['quarter_index'],'draft':copy.deepcopy(draft),'request':copy.deepcopy(payload)})
        slot['disposition']=payload['action']
        if payload['action']=='defer':
            request.update(quarter=target,status='queued')
            draft.update(quarter=target,status='deferred',slot_id=f"q{target}-special-{request['id']}")
        else:
            request['status']='cancelled'
            s['event_drafts'].remove(draft)
    return atomic(state,'defer-free-action:'+payload['id'],action)


def publish_event(state,event):
    # 입력틀은 unwrap에서 성과표까지 검수한다. 원시 입력만 여기서 펼친다.
    if 'draft_version' in event:
        event=dependency('사건입력틀').unwrap(state,event,'publish',SimpleNamespace(**globals()))
    else:
        event=dependency('표준성과표').expand(event,SimpleNamespace(**globals()),state)
    event=copy.deepcopy(event)
    population_slot=next((r for r in state['schedule'] if r['id']==event.get('slot_id')),None)
    event=dependency('인구정착보상').prepare(state,event,population_slot,SimpleNamespace(**globals()))
    review_free_action_origin(state,event)
    distribution_slot=next((r for r in state['schedule'] if r['id']==event.get('slot_id')),None)
    for choice in event.get('choices',[]):dependency('성장보상배분').prepare(choice,state,distribution_slot)
    event=dependency('왕권정책').publication(dependency('효과선정').prepare(event))
    if event.get('type')=='project_start':return dependency('장기착수').publish(state,event,SimpleNamespace(**globals()))
    slot=next((r for r in state['schedule'] if r['id']==event['slot_id']),None)
    if slot and slot.get('generation_version') in (1,2):
        event=dependency('사건생성절차').hydrate(event,slot,SimpleNamespace(**globals()))
    event=copy.deepcopy(event)
    dependency('인물분야').validate_event(state,event,slot or {})
    dependency('정치사건').validate_alignment(state,event,SimpleNamespace(**globals()))
    dependency('합의정치이전').validate(state,event,SimpleNamespace(**globals()))
    dependency('외교사건').validate_publication(state,event)
    if dependency('외교사건').registry(state)['enabled'] or dependency('인물분야').active(state):
        bases=[c['basis'] for c in event['choices']]+([event['opponent']['basis']] if event.get('opponent') else [])
        require(all(not b.get('attitude_countries') for b in bases),'신규 외교 체계는 태도를 판정보정으로 사용하지 않음')
    if event['type']=='policy_competition':
        event['numbered_policy']=load('번호판정규칙.json')
        for c in event['choices']:
            for g in GRADES[:3]:
                c['execution_by_grade'][g]=('none' if c['mode']=='project' else 'choice') if c['number']==1 else 'winner'
    def action(s):
        dialogue=dependency('대사검수');dialogue.validate_event(event)
        require(s['phase']=='open' and s['schedule'],'편성 후 사건 공개 가능')
        require(event['id'] not in s['events'],'사건ID 중복')
        slot=next((r for r in s['schedule'] if r['id']==event['slot_id']),None)
        require(slot is not None and not any(r['slot_id']==slot['id'] for r in s['events'].values() if r['quarter']==s['quarter_index']),'슬롯 누락/중복')
        require(event['field_ids']==slot['field_ids'],'추출 분야 사후 변경 금지')
        require(event['type'] in ('policy_competition','actual_opposition'),'일반사건2종만 지원')
        event_types=dependency('사건유형검수');event_types.validate_event(event, require_situation=True)
        require(all(text(event.get(k)) for k in ('title','speech')),'사건 제목/보고대사 누락')
        person(s,event['reporter_id'])
        choices=event['choices']
        if event.get('free_action_version')==2:allowed=(1,)
        elif event['type']=='policy_competition':allowed=(1,2) if event.get('free_action') else (3,)
        else:allowed=(3,) if event.get('opponent',{}).get('country') else (1,3)
        require(len(choices) in allowed and [c['number'] for c in choices]==list(range(1,len(choices)+1)),'정책경쟁/외국대항은3안·국내 실제대항은1또는3안·연속번호 필요')
        require(event.get('free_action') is True or choices[0]['proposer_id']==event['reporter_id'],'1번은 보고자 본인 제안·자유행동은 대표 집행자 자유 지정')
        require(event.get('free_action') or len({c['proposer_id'] for c in choices})==len(choices),'서로 다른 제안자 필요')
        record=copy.deepcopy(event);record['quarter']=s['quarter_index'];record['status']='published'
        record['type_validation_version']=event_types.VERSION
        record['dialogue_validation_version']=dialogue.VERSION
        require(set(event['result_speech'])==set(GRADES) and all(text(v) for v in event['result_speech'].values()),'등급별 결과 대사 누락')
        record['rules_hash']=rules_hash()
        record['bonuses']={};record['completion_bonuses']={}
        for c in record['choices']:
            apply_cost_profile(c)
            dependency('사건생성절차').validate_deficit_choice(s,c,slot,SimpleNamespace(**globals()))
            validate_choice(s,c,record)
            price_choice(s,c)
            if dependency('상대판정').active(s):dependency('과업보상').attach(c,dependency('상대판정').publication_rule())
            if dependency('상대판정').active(s):dependency('시대작업량').attach(s,c,slot.get('node_id'),SimpleNamespace(**globals()),force=dependency('상대판정').publication_rule()['version']=='integrated-v2')
            c['disclosure']=disclose_choice(s,c)
            if record['type']=='actual_opposition' and record['opponent'].get('country'):
                country=record['opponent']['country'];kind=c['foreign_action']
                c['disclosure']['attitude']=country+' 태도: '+('미수교·미등록 유지' if country not in s['attitudes'] else '성공·실패 등급별 −1/−2/−3' if kind=='강경' else '성공계열 +1/+2/+3 · 실패계열 −1/−2/−3' if kind=='협상' else '변화 없음')
            if c.get('effect_review',{}).get('primary')=='diplomatic_attitude':
                c['disclosure']['attitude']=c['effect_review']['country']+' 태도: 공개한 등급별 직접효과 적용'
            if c.get('project_spec',{}).get('facility_capacity'):
                spec=c['project_spec'];item=spec['facility_capacity']
                c['disclosure']['targets'].append('준공·가동 후 시설 역량 '+item['field_name']+' +'+str(item['modifier'])+' · '+spec['facility_location']+' · '+spec['facility_scale']+' · '+spec['facility_technology']+' · 운영: '+spec['facility_operation'])
            record['bonuses'][str(c['number'])]=basis(s,c['basis'],record['field_ids'],person_id=c['proposer_id'],experience_field_ids=[c['component_spec']['field_id']])
            if c['mode']=='project':record['completion_bonuses'][str(c['number'])]=completion_basis(s,c)
            for t in c['growth_targets']:
                s['offered_opportunities'].append({'event_id':record['id'],'choice':c['number'],'quarter':s['quarter_index'],**copy.deepcopy(t)})
        if record['type']=='policy_competition':
            record['baseline_bonus']=basis(s,{k:v for k,v in choices[0]['basis'].items() if k not in ('capacity_reviews','supporting_factions')},record['field_ids'],person_id=choices[0]['proposer_id'],experience_field_ids=[choices[0]['component_spec']['field_id']])
            require(len({tuple(sorted(c['basis']['fields'])) for c in choices})==len(choices),'정책대안 판정조합 중복')
            main=[c['growth_targets'][0]['score'] if c['growth_targets'] else next((x['parameter'] for x in c['effects_by_grade']['성공'] if x['kind']=='finance_rule'),None) for c in choices]
            if record.get('effect_selection_version'):
                require(len({c['response']['action'] for c in choices})==len(choices),'정책대안의 구체 행동 중복')
            else:require(len(set(main))==len(choices),'정책대안 주된 성과 분야 중복')
        else:
            opponent=record['opponent'];require(text(opponent['name']) and text(opponent['action']) and text(opponent['failure_effect']),'실제 상대 행동/피해 공개 필요')
            require(opponent['basis']['country']==(opponent.get('country') or '조선'),'실제 상대는 상대 국가의 국정 사용')
            transfer=record.get('faction_transfer')
            if transfer:
                require(not opponent.get('country'),'외국상대 국내파벌 이전 금지')
                require(set(transfer)=={'ours','other'} and all(v in s['factions'] for v in transfer.values()) and transfer['ours']!=transfer['other'],'파벌 이전 대상 오류')
                require(all(person(s,c['proposer_id'])['faction']==transfer['ours'] for c in choices),'선택지 제안자와 수혜파벌 불일치')
                require((record.get('political_alignment_review',{}).get('transfer_faction') if record.get('political_alignment_review') else opponent.get('faction'))==transfer['other'],'상대 파벌 불일치')
            require(not opponent.get('country') or not opponent.get('faction'),'외국상대 국내 파벌 보정 금지')
            record['automatic_faction_transfer']=not bool(opponent.get('country')) and (not record.get('political_alignment_review') or record['political_alignment_review'].get('transfer_faction') is not None)
            if not opponent.get('country'):
                require(opponent.get('faction') in s['factions'] and text(opponent.get('faction_basis_reason')),'국내 실제 상대의 지지기반 연결 파벌과 근거 필요')
            record['opponent_bonus']=copy.deepcopy(record['free_action_origin']['opponent_bonus']) if record.get('free_action_version')==2 else basis(s,opponent['basis'],record['field_ids'],faction_id=opponent.get('faction'),include_capacity=False)
            if opponent.get('country') and event.get('free_action_version')!=2:
                require({c['foreign_action'] for c in choices}=={'강경','협상','회피'},'외교대항은 강경/협상/회피 각1개')
        dependency('상대판정').publication(s,record,slot,SimpleNamespace(**globals()))
        if not dependency('상대판정').is_integrated(record):
            require(record.get('difficulty') in POLICY['judgment']['difficulty'],'난이도 누락')
        record['disclosure_hash']=digest({k:v for k,v in record.items() if k not in ('status','disclosure_hash')})
        dependency('외교사건').on_publish(s,record)
        s['events'][record['id']]=record
        if 'recent_event_concepts' in s:dependency('사건반복검수').remember_event(s,record)
        s['event_drafts']=[d for d in s.get('event_drafts',[]) if d['slot_id']!=record['slot_id']]
    return atomic(state,'publish:'+event['id'],action)


def prepare_policy(state,event):
    require(event.get('type')=='policy_competition' and event.get('free_action') is True,'자유행동 정책 사전공개만 허용')
    require(len(event.get('choices',[])) in (1,2),'기본1안 또는 논의 후2안 필요')
    checked=publish_event(state,event)['events'][event['id']]
    def action(s):
        draft=copy.deepcopy(checked);draft['status']='awaiting_player_free_action';draft['raw_input']=copy.deepcopy(event)
        s['event_drafts']=[d for d in s.get('event_drafts',[]) if d['slot_id']!=event['slot_id']]+[draft]
    return atomic(state,'prepare-policy:'+event['id'],action)


def prepare_opposition(state,event):
    require(event.get('type')=='actual_opposition','실제대항 사전공개만 허용')
    checked=publish_event(state,event)['events'][event['id']]
    def action(s):
        prior=[d for d in s.get('event_drafts',[]) if d['slot_id']==event['slot_id']]
        s.setdefault('opposition_preparation_corrections',[]).append({'quarter':s['quarter_index'],'previous':copy.deepcopy(prior),'reason':'실제대항 완성안 사전 검수·추가 보정 대기'})
        draft=copy.deepcopy(checked);draft['status']='awaiting_capacity_requests';draft['raw_input']=copy.deepcopy(event)
        s['event_drafts']=[d for d in s.get('event_drafts',[]) if d['slot_id']!=event['slot_id']]+[draft]
        s['report_result_ids']=[event['id']]
    return atomic(state,'prepare-opposition',action)


def rules_payload(policy):
    growth=copy.deepcopy(GROWTH.RULE)
    # 국정점수 직접효과 설명의 범위 명확화는 계산 변경이 아니다.
    # 기공개 규칙 해시는 유지하고 새 효과 규칙은 사건별 버전/공개 해시로 고정한다.
    if growth['direct_change']=='국정점수의 일반 개발 성과는 성장률 보정으로 반영한다. 전쟁 파괴·영토 편입 등 기반 자체 변화는 국정점수를 직접 증감한다. 동일 효과를 중복 지급하지 않는다.':
        growth['direct_change']='일반 개발은 성장률만;전쟁 파괴/영토 편입 등 기반 자체 변화는 직접 증감·동일 효과 이중 지급 금지'
    growth['other_benefits']['foreign_attitude']='협상성공이상+1·강경선택-1·회피0·미수교관계자동생성금지'
    legacy_royal='직접 선택 최초판정 성공이상 왕권+1·D10 실제대항/정책대항 패배−1·비대항/D20착수 실패0·원점수 하한0·감쇠없음·장기착수포함·자동정산/자동착수/완료제외·소급없음'
    growth['other_benefits']['royal']=legacy_royal
    central=copy.deepcopy(GROWTH.CENTRAL_RULE)
    central['royal_success_flat_bonus_rule']=legacy_royal
    central['royal_success_flat_bonus']=True
    central['royal_outcome']['version']=1
    central['royal_outcome'].pop('mode',None)
    central['royal_outcome'].pop('success_by_grade',None)
    central['royal_outcome'].pop('opposed_failure_by_grade',None)
    return [policy,growth,LINKS.CATALOG,COST_POLICY,central,load('외국중앙성장률.json')]


def rules_hash():return digest(rules_payload(POLICY))


def compatibility_signature():
    policy={k:v for k,v in POLICY.items() if k not in ('compatible_published_hashes','compatible_rule_signature','compatibility_reason')}
    return digest(rules_payload(policy))


def participants(choice):
    if choice.get('total_terms_version')==1:return 1
    return max(1,len({(t['country'],t['node_id']) for t in choice['growth_targets'] if t['scope']=='node'}))


def duration_participants(choice):
    if choice.get('total_terms_version')==1:return 1
    distribution=choice.get('growth_distribution',{})
    return len(distribution['node_ids']) if distribution.get('version')==2 else participants(choice)


def legacy_project_terms(choice,result_grade):
    n=participants(choice);spec=choice['project_spec']
    duration=int(num(spec['duration']['base']));cash=num(spec['cash']['base'])
    discount={'대성공':1,'초성공':2,'대실패':-1,'초실패':-2}.get(result_grade,0)
    if discount>0:
        reduction=min(discount,duration-int(num(spec['duration']['min'])))
        duration-=reduction;discount-=reduction
        cash-=min(num(discount)*economy_multiplier(choice),cash-num(spec['cash']['min']))
    elif discount<0:
        increase=min(-discount,int(num(spec['duration']['max']))-duration)
        duration+=increase;discount+=increase
        cash+=min(num(-discount)*economy_multiplier(choice),num(spec['cash']['max'])-cash)
    return cash*n,duration*duration_participants(choice)


def project_terms(choice,result_grade):
    if choice.get('army_action'):
        spec=choice['project_spec']
        return num(spec['cash']['base']),int(spec['duration']['base'])
    workload=choice.get('workload_duration')
    if not workload:return legacy_project_terms(choice,result_grade)
    working=copy.deepcopy(choice)
    working['project_spec']['duration']=copy.deepcopy(workload['converted'])
    return legacy_project_terms(working,result_grade)


def project_reward_duration(choice,result_grade):
    """보상은 수행력 환산 전 기존 등급 조정 기간으로 고정한다."""
    return legacy_project_terms(choice,result_grade)[1]//duration_participants(choice)


def change_direct(s,e,changes,deferred):
    if e['kind']=='population_inflow':
        validate_direct(s,e)
        received=s.setdefault('population_inflows',{})
        require(e['inflow_id'] not in received,'같은 외부 유입 인구 중복 지급 금지')
        node=s['countries']['조선']['nodes'][e['node_id']];before=node['population']
        node['population']+=e['delta']
        received[e['inflow_id']]={**copy.deepcopy(e),'quarter':s['quarter_index']}
        changes.append({'label':node['name']+' 외부 인구 유입·정착','before':before,'after':node['population']})
        return
    if e['kind']=='register_attitude':
        dependency('외교협력').register_initial_attitude(s,e,changes,SimpleNamespace(**globals()));return
    if e['kind']=='retire_negative_modifier':
        item=next((m for m in s['modifiers'] if m['id']==e['modifier_id']),None)
        if item is None:
            deferred.append({'kind':'부정 역량 해소','reason':'이미 해소한 구성·중복 반영 없음'})
            return
        country=item.get('country','조선');field=item['field_id']
        before=sum(m['modifier'] for m in s['modifiers'] if m.get('country','조선')==country and m['field_id']==field)
        s['modifiers']=[m for m in s['modifiers'] if m['id']!=item['id']]
        s.setdefault('retired_modifiers',[]).append({'item':copy.deepcopy(item),'quarter':s['quarter_index'],'reason':e['reason'],'status':'해소·현재 역량 합산 제외·과거 판정 보존'})
        changes.append({'label':item['name']+' 해소 · '+LINKS.ALL_FIELDS[field]['name']+' 역량','before':before,'after':before-item['modifier']})
        return
    if e['kind']=='dismissal':
        validate_direct(s,e);p=s['people'][e['person_id']];office=p['office']
        p.update(office='전 '+office,active_at_start=False,status='파직',dismissed_quarter=s['quarter_index'])
        s.setdefault('vacant_offices',{})[office]={'previous_person_id':p['id'],'vacated_quarter':s['quarter_index'],'status':'후임 미정'}
        changes.append({'label':'관직 파직','name':p['name'],'office':office})
        return
    if e['kind']=='investigation_unit':
        units=s.setdefault('investigation_units',{})
        require(e['unit_id'] not in units,'같은 특별조사단 중복 설치 금지')
        units[e['unit_id']]={k:copy.deepcopy(v) for k,v in e.items() if k not in ('kind','delta','reason')}
        units[e['unit_id']].update(status='active',created_quarter=s['quarter_index'])
        changes.append({'label':'특별조사단 설치','name':e['name']})
        return
    validate_direct(s,e);delta=num(e['delta'])
    if e['kind']=='finance_rule':
        key=e['parameter'];policy=s.setdefault('fiscal_policy',{});before=num(policy.get(key,1));value=num(e['value'])
        after=(before*value if e.get('stacking')=='multiply' else min(before,value)) if key=='civil_multiplier' else max(before,value)
        policy[key]=after
        note='기존 계수에 곱하여 누적' if key=='civil_multiplier' and e.get('stacking')=='multiply' else '동일계수중복누적없음'
        changes.append({'label':'재정식 '+key+' (다음Q2정산부터·'+note+')','before':before,'after':after})
        return
    if e['kind']=='cash':
        before=num(s['cash']);after=before+delta
        require(delta>=0 or after>=0,'현금 부족·직접 거래 취소')
        s['cash']=after;changes.append({'label':'현금','before':before,'after':after})
    elif e['kind']=='attitude':
        country=e['country'];before=num(s['attitudes'][country]);after=max(Decimal(0),min(Decimal(100),before+delta))
        s['attitudes'][country]=after;changes.append({'label':country+' 태도','before':before,'after':after})
    elif e['scope']=='central':
        scores=s['countries'][e['country']]['central'];before=num(scores[e['score']]);after=max(Decimal(0),before+delta)
        scores[e['score']]=after
        changes.append({'label':e['country']+' '+e['score'],'before':before,'after':after})
    else:
        node=s['countries'][e['country']]['nodes'][e['node_id']]
        before=num(node['scores'][e['score']]);after=max(Decimal(0),before+delta)
        node['scores'][e['score']]=after
        changes.append({'label':e['country']+' '+node['name']+' '+e['score'],'before':before,'after':after})


def apply_growth(s,choice,result_grade,key,changes,deferred):
    if choice.get('project_spec',{}).get('university'):
        return dependency('대학설립').growth(s,choice,result_grade,key,changes,deferred,SimpleNamespace(**globals()))
    targets=dependency('성장보상배분').targets(s,choice)
    growth_grade,growth_sign=dependency('효과선정').completion_growth(choice,result_grade)
    applicable=targets if growth_sign else []
    if choice['mode']=='project':
        duration=int(choice.get('reward_duration',num(choice['project_spec']['duration']['base'])))
        kind='장기1~3' if duration<=3 else '장기4~6' if duration<=6 else '장기7이상'
    else:kind=choice['reward_kind']
    die=None
    if applicable and growth_grade in SUCCESS:
        sides=GROWTH.RULE['reward_multipliers'][kind]['die']
        if sides:die=roll(s,key+':reward',sides)
    for target_index,t in enumerate(applicable):
        target(s,t)
        effect=GROWTH.make_effect(choice['policy_id'],t.get('node_id'),t['score'],growth_grade,s['quarter_index'],
                                  reward_kind=kind,die_result=die,extra_burden=choice['extra_burden'])
        if growth_grade in SUCCESS:
            effect['annual_pp']=str(num(effect['annual_pp'])*economy_multiplier(choice))
        effect['annual_pp']=str(num(effect['annual_pp'])*growth_sign*dependency('과업보상').multiplier(choice))
        if choice.get('growth_distribution'):
            pool=num(effect['annual_pp'])
            effect['annual_pp']=str(dependency('성장보상배분').amounts(pool,len(applicable))[target_index])
            effect['growth_distribution']={'version':1,'method':'equal','count':len(applicable),'total_annual_pp':str(pool)}
        effect['country']=t['country']
        if num(effect['annual_pp'])!=0:
            existing=[e for e in s['effects'] if (e['country'],e['node_id'],e['field'],e['source_id'])==(t['country'],t.get('node_id'),t['score'],choice['policy_id']) and e['end']>effect['start']]
            require(not existing or choice.get('renewal') is True,'같은 정책의 중복 효과·갱신 선언 필요')
            for e in existing:e['end']=effect['start']
            s['effects'].append(effect)
            location='중앙' if t['scope']=='central' else s['countries'][t['country']]['nodes'][t['node_id']]['name']
            change={'label':t['country']+' '+location+' '+t['score']+' 연성장 보정','annual_pp':effect['annual_pp'],'start':effect['start'],'end':effect['end'],'reward_die':die}
            if choice.get('total_terms_version')==1 and choice.get('growth_distribution'):
                change['growth_pool']={'id':choice['policy_id'],'field':t['score'],'total':str(pool),'count':len(applicable),'nodes':[s['countries'][x['country']]['nodes'][x['node_id']]['name'] for x in applicable]}
            changes.append(change)
    if targets:
        s['opportunities'].append({'opportunity_id':key,'quarter':s['quarter_index'],'grade':result_grade,'stage':'completion' if choice['mode']=='project' else 'immediate','targets':copy.deepcopy(targets)})


def register_component(s,choice,result_grade,key,changes):
    if result_grade not in ('초성공','초실패'):return None
    spec=copy.deepcopy(choice['component_spec']);positive=result_grade=='초성공'
    if dependency('인물분야').active(s) and spec['field_id'] not in LINKS.PERSON_FIELDS:
        spec['field_id']=dependency('인물분야').old_target(spec['field_id'])
    category=dependency('보정분류').category(spec,positive)
    prefix='success' if positive else 'failure'
    before_summary=sum(m['modifier'] for m in s['modifiers'] if m['field_id']==spec['field_id'] and m.get('country','조선')=='조선')
    ident=key+':component'
    require(not any(m['id']==ident for m in s['modifiers']),'보정치 중복등록')
    item={'id':ident,'field_id':spec['field_id'],'field_name':LINKS.ALL_FIELDS[spec['field_id']]['name'],
          'sign':'positive' if positive else 'negative','name':spec['success_name'] if positive else spec['failure_name'],
          'kind':'field_experience','category':category,'category_basis':spec.get(prefix+'_basis'),'country':'조선',
          'scope':LINKS.ALL_FIELDS[spec['field_id']]['name']+' 분야 전체','condition':None,
          'no_double_counting':'동일 결과ID 중복등록/자동적용과명시적용 중복가산 금지',
          'modifier':1 if positive else -1,'status':'실제 초등급 결과 등록','source':key}
    s['modifiers'].append(item)
    changes.append({'label':'등록 보정치','name':item['name'],'modifier':item['modifier'],'field_id':item['field_id'],'field_name':item['field_name'],'before_summary':before_summary,'after_summary':before_summary+item['modifier']})
    return item


def unselected_competition_bonus(bonus):
    """공개 스냅샷에서 미선택안의 양수·0·음수 역량을 모두 제외한다."""
    result=copy.deepcopy(bonus)
    result['parts']={k:v for k,v in bonus['parts'].items() if not k.endswith(' 역량')}
    result['total']=sum(result['parts'].values())
    for key in ('automatic_modifier_ids','applied_modifier_ids','applied_capacity_field_ids'):
        result[key]=[]
    result['excluded']=[]
    result['capacity_application']='unselected-none'
    return result


def authorize_project_overdraft(state,payload):
    """사용자가 특정 선택 장기사업에 명시한 사업비 한도만 허용한다."""
    def action(s):
        event=s['events'][payload['event_id']]
        require(s['phase']=='open' and event['status']=='published','미판정 공개 사건만 승인 가능')
        choice=next(c for c in event['choices'] if c['number']==payload['choice'])
        require(choice['mode']=='project' and text(payload.get('player_text')),'장기사업과 사용자 명시 승인 원문 필요')
        limit=num(payload['cost_limit'],True)
        require(limit>0,'적자 허용 사업비 한도는 양수')
        s.setdefault('original_project_overdrafts',{})[event['id']]={'choice':choice['number'],'cost_limit':limit,'player_text':payload['player_text']}
    return atomic(state,'authorize-project-overdraft:'+payload['event_id'],action)


def resolve_event(state,event_id,choice_number,*,extra_budget=0,royal=False):
    if state['events'].get(event_id,{}).get('type')=='project_start':return dependency('장기착수').resolve(state,event_id,choice_number,extra_budget,royal,SimpleNamespace(**globals()))
    def action(s):
        require(s['phase']=='open','열린 분기에서만 판정')
        royal_basis=num(s['countries']['조선']['central']['왕권'])
        event=s['events'][event_id]
        require(event['quarter']==s['quarter_index'] and event['status']=='published','사건 미공개/이미 판정/다른 분기')
        require(compatible_rules_hash(event['rules_hash']),'공개 후 적용 규정 변경·재검수 필요')
        require(digest({k:v for k,v in event.items() if k not in ('status','disclosure_hash')})==event['disclosure_hash'],'공개 후 선택지/보정 변경 감지')
        if event.get('workload_rule'):
            event=copy.deepcopy(event)
            for c in event['choices']:
                dependency('시대작업량').freeze_duration(s,c,event['relative_node_id'],SimpleNamespace(**globals()))
        require(type(choice_number) is int and 1<=choice_number<=len(event['choices']),'선택 번호 오류')
        require(type(extra_budget) is int and 0<=extra_budget<=2 and type(royal) is bool,'추가예산/왕권 입력 오류')
        require(not royal or not s['royal_used'],'왕권 턴당1회')
        original=event['choices'][choice_number-1]
        # 모든 가능한 집행안의 비용을 확인해 추첨 후 자금부족으로 선택을 되돌리는 일을 막는다.
        numbered=bool(event.get('numbered_policy'))
        nonopposed=numbered and choice_number==1
        possible=[original] if numbered else event['choices'] if event['type']=='policy_competition' else [original]
        worst=Decimal(0)
        for c in possible:
            if c['mode']=='project':base=max(project_terms(c,g)[0] for g in GRADES)
            else:base=num(c['cash_cost'])*participants(c)
            loss=max([sum((-num(e['delta']) for e in effects if e['kind']=='cash' and num(e['delta'])<0),Decimal(0)) for effects in c['effects_by_grade'].values()])
            worst=max(worst,base+loss)
        budget_cost=num(extra_budget)*economy_multiplier(original)
        authorization=s.get('policy_competition_overdrafts',{}).get(event_id)
        allow_opponent_deficit=bool(authorization and event['type']=='policy_competition' and authorization.get('choice')==choice_number and text(authorization.get('player_text')))
        if numbered and not nonopposed:allow_opponent_deficit=True
        project_auth=s.get('original_project_overdrafts',{}).get(event_id)
        allowed_project_cost=max((project_terms(original,g)[0] for g in GRADES if original['execution_by_grade'][g]=='choice'),default=Decimal(0)) if original['mode']=='project' else Decimal(0)
        allow_project_deficit=bool(project_auth and project_auth.get('choice')==choice_number and text(project_auth.get('player_text')) and original['mode']=='project' and extra_budget==0 and allowed_project_cost<=num(project_auth['cost_limit']))
        cash_policy=dependency('현금운영')
        policy_choices=possible+([event['choices'][0]] if numbered and not nonopposed else [])
        allow_auto_deficit=cash_policy.preflight(s,policy_choices,SimpleNamespace(**globals()),extra_budget=extra_budget)
        deferred_payment=dependency('대학설립').payment(s,original,SimpleNamespace(**globals()))
        allow_original_deficit=allow_project_deficit or bool(deferred_payment)
        if allow_auto_deficit:
            allow_original_deficit=True
        elif deferred_payment:
            require(extra_budget==0,'후불 승인은 사업비에만 적용·추가예산 제외')
        elif allow_project_deficit:
            require(not any(e['kind']=='cash' and num(e['delta'])<0 for effects in original['effects_by_grade'].values() for e in effects),'승인 사업비 외 현금 손실 별도 승인 필요')
        elif allow_opponent_deficit:
            own_cost=max(project_terms(original,g)[0] for g in GRADES) if original['mode']=='project' else num(original['cash_cost'])*participants(original)
            allow_original_deficit=bool((authorization or {}).get('allow_original_cost') is True and original['mode']=='immediate' and budget_cost==0 and num(authorization.get('original_cost_limit',0),True)>=own_cost)
            required_cost=worst if numbered else own_cost
            require(allow_original_deficit or (required_cost==0 and budget_cost==0) or num(s['cash'])>=required_cost+budget_cost,'선택안 자체 비용·추가예산 현금 부족')
        else:
            require(worst+budget_cost==0 or num(s['cash'])>=worst+budget_cost,'공개된 최대 집행비/실패 손실을 감당할 현금 부족')
        before_cash=num(s['cash']);s['cash']=before_cash-budget_cost
        our_bonus=event['bonuses'][str(choice_number)]['total']+extra_budget
        if royal:our_bonus+=tier(s['countries']['조선']['central']['왕권']);s['royal_used']=True
        relative_result=None
        if event.get('relative_rule'):
            royal_value=tier(s['countries']['조선']['central']['왕권']) if royal else 0
            relative_result,current_bonus=dependency('상대판정').resolve(s,event,original,SimpleNamespace(**globals()),royal=royal_value,budget=extra_budget)
            our_bonus=current_bonus['total']+extra_budget+royal_value
            pd=relative_result['draw'];margin=relative_result['z'];player_final=margin
            outcome=relative_result['grade'];adjustment=0;dc=None;roleplay_dc=None
            opponent_bonus=None;opponent=None;opponents=[];opponent_name=''
            if not nonopposed:
                opponent_bonus=event['baseline_bonus'] if numbered else event['opponent_bonus']
                opponent={'choice':1 if numbered else None,'die':None,'bonus':opponent_bonus['total'],'final':None}
                opponents=[opponent]
                opponent_name=s['people'][event['reporter_id']]['name'] if numbered else event['opponent']['name']
        else:
            roleplay_dc=dependency('역할극난이도').adjustment(s,event,choice_number,SimpleNamespace(**globals()))
            pd=roll(s,event_id+':choice:'+str(choice_number),10)
            adjustment=0 if nonopposed else POLICY['judgment']['difficulty'][event['difficulty']]
            player_final=pd+our_bonus+adjustment
            dc=event['numbered_policy']['nonopposed_dc'][event['difficulty']] if nonopposed else None
            if roleplay_dc is not None:
                require(nonopposed,'역할극DC는 비대항만 적용')
                dc=roleplay_dc['final_dc']
            if nonopposed:
                opponent=None;opponents=[];opponent_name='';opponent_bonus=None
            elif numbered:
                die=roll(s,event_id+':choice:1',10)
                opponent_bonus=event['baseline_bonus']
                opponent={'choice':1,'die':die,'bonus':opponent_bonus['total'],'final':die+opponent_bonus['total']}
                opponents=[opponent];opponent_name=s['people'][event['reporter_id']]['name']
            elif event['type']=='policy_competition':
                opponents=[]
                for c in event['choices']:
                    if c['number']==choice_number:continue
                    die=roll(s,event_id+':choice:'+str(c['number']),10)
                    competing_bonus=unselected_competition_bonus(event['bonuses'][str(c['number'])])
                    opponents.append({'choice':c['number'],'die':die,'bonus':competing_bonus['total'],'final':die+competing_bonus['total']})
                opponent=max(opponents,key=lambda r:(r['final'],-r['choice']))
                opponent_name=s['people'][event['choices'][opponent['choice']-1]['proposer_id']]['name']
            else:
                die=roll(s,event_id+':actual_opponent',10)
                opponent={'choice':None,'die':die,'bonus':event['opponent_bonus']['total'],'final':die+event['opponent_bonus']['total']}
                opponents=[opponent];opponent_name=event['opponent']['name']
            if not numbered:opponent_bonus=unselected_competition_bonus(event['bonuses'][str(opponent['choice'])]) if opponent['choice'] else event['opponent_bonus']
            margin=player_final-(dc if nonopposed else opponent['final']);outcome=grade(margin)
        execution=original['execution_by_grade'][outcome]
        actual=event['choices'][opponent['choice']-1] if execution=='winner' else original
        changes=[];deferred=[]
        s['selected_opportunities'].append({'event_id':event_id,'quarter':s['quarter_index'],'stage':'start' if original['mode']=='project' else 'immediate','targets':copy.deepcopy(original['growth_targets'])})
        if execution=='none':
            for e in original['effects_by_grade'][outcome]:change_direct(s,e,changes,deferred)
            deferred.append({'kind':'사업집행','reason':'공개한 미착수/미집행 조건'})
        elif actual['mode']=='project':
            cost,duration=project_terms(actual,outcome)
            s['cash']=num(s['cash'])-(0 if deferred_payment and execution=='choice' else cost)
            require(cost==0 or num(s['cash'])>=0 or (allow_opponent_deficit and execution=='winner') or allow_auto_deficit or (allow_project_deficit and execution=='choice' and cost<=num(project_auth['cost_limit'])),'장기 착수비 부족')
            for e in actual['effects_by_grade'][outcome]:change_direct(s,e,changes,deferred)
            spec=actual['project_spec']
            require(spec.get('project_type') in PROJECT_TYPES,'장기사업 유형 지정·재공개 필요')
            completion_bonus=freeze_start_capacities(event['baseline_bonus'] if numbered and execution=='winner' else event['bonuses'][str(actual['number'])])
            ident=event_id+':project'
            stored_choice=copy.deepcopy(actual);stored_choice['reward_duration']=project_reward_duration(actual,outcome)
            s['projects'][ident]={'id':ident,'source_event':event_id,'title':actual['title'],'choice':stored_choice,'reporter_id':actual['proposer_id'],
                'started':s['quarter_index'],'due':s['quarter_index']+duration,'status':'active','paid':cost,'duration':duration,
                'completion_dc':spec['completion_dc'],'completion_bonus':completion_bonus,'start_grade':outcome,'rules_hash':event['rules_hash']}
            if event.get('relative_rule'):
                s['projects'][ident]['relative_rule']=copy.deepcopy(event['relative_rule'])
                s['projects'][ident]['completion_bonus']=freeze_start_capacities(event['baseline_bonus'] if execution=='winner' else current_bonus)
            dependency('대학설립').start(s,s['projects'][ident],deferred_payment,changes,SimpleNamespace(**globals()))
            dependency('군사자산').reserve(s,s['projects'][ident],SimpleNamespace(**globals()))
            dependency('육군훈련').reserve(s,s['projects'][ident],SimpleNamespace(**globals()))
            dependency('군역시범').start(s,s['projects'][ident])
            if spec.get('facility_capacity'):
                item=copy.deepcopy(spec['facility_capacity']);item['id']=ident+':facility-capacity'
                s.setdefault('facility_modifier_reservations',[]).append({'project_id':ident,'status':'pending','modifier':item})
            changes.append({'label':'장기 착수','project_id':ident,'paid':s['projects'][ident]['paid'],'duration':duration,'due':s['quarter_index']+duration})
        else:
            cost=num(actual['cash_cost'])*participants(actual);s['cash']=num(s['cash'])-cost
            for e in actual['effects_by_grade'][outcome]:change_direct(s,e,changes,deferred)
            apply_growth(s,actual,outcome,event_id+':immediate',changes,deferred)
            dependency('육군훈련').recruit(s,actual,event_id,outcome,changes,SimpleNamespace(**globals()))
        # 파벌 이전은 최종 국내 상대와1회. 외국을 국내 파벌에 임의 연결하지 않는다.
        if event['type']=='policy_competition' and not nonopposed and not any(s['people'][c['proposer_id']]['role']=='외국 인물' for c in (original,event['choices'][opponent['choice']-1])):
            ours=s['people'][original['proposer_id']]['faction'];other=s['people'][event['choices'][opponent['choice']-1]['proposer_id']]['faction']
            if ours!=other:
                sides=3 if outcome in ('초성공','초실패') else 2 if outcome in ('대성공','대실패') else 1
                amount=roll(s,event_id+':faction',sides)*dependency('효과선정').faction_multiplier(event,original)
                donor,receiver=(other,ours) if outcome in SUCCESS else (ours,other)
                amount=min(num(s['factions'][donor]),num(amount))
                faction_before={donor:num(s['factions'][donor]),receiver:num(s['factions'][receiver])}
                s['factions'][donor]=faction_before[donor]-amount;s['factions'][receiver]=faction_before[receiver]+amount
                changes.append({'label':'파벌 이전','from':donor,'to':receiver,'amount':amount,'faction_before':faction_before,'faction_after':{donor:s['factions'][donor],receiver:s['factions'][receiver]}})
        if event['type']=='actual_opposition':
            actual_faction_transfer(s,event,original,outcome,changes)
        dependency('합의정치이전').apply(s,event,original,outcome,changes,SimpleNamespace(**globals()))
        if event['type']=='actual_opposition' and event['opponent'].get('country'):
            c=event['opponent']['country'];action_kind=original['foreign_action']
            delta=dependency('효과선정').foreign_attitude_delta(action_kind,outcome,original.get('foreign_attitude_version',1))
            if original.get('effect_review',{}).get('primary')=='diplomatic_attitude' or 'diplomatic_attitude' in original.get('effect_review',{}).get('secondary',[]):delta=0
            if c in s['attitudes'] and delta:change_direct(s,{'kind':'attitude','country':c,'delta':delta,'reason':'공개한 외교 행동 효과'},changes,deferred)
            elif c not in s['attitudes']:deferred.append({'kind':'외교태도','reason':'미수교·관계값 미등록 유지','country':c})
        if allow_auto_deficit:cash_policy.record(s,before_cash,event_id,SimpleNamespace(**globals()))
        if num(s['cash'])<num(s.get('authorized_cash_floor',0)):
            require((allow_opponent_deficit and execution=='winner') or (allow_original_deficit and execution=='choice'),'사용자 승인 범위 이외 음수현금 금지')
            if numbered:s.setdefault('numbered_policy_overdrafts',[]).append({'event_id':event_id,'adopted':actual['number'],'before':before_cash,'after':num(s['cash'])})
            s['authorized_cash_floor']=num(s['cash'])
            changes.append({'label':'사용자 승인 선택안 집행 적자' if execution=='choice' else '사용자 승인 상대안 집행 적자','before':before_cash,'after':num(s['cash'])})
        register_component(s,actual,outcome,event_id,changes)
        reported_bonus=copy.deepcopy(current_bonus if relative_result else event['bonuses'][str(choice_number)])
        if extra_budget:reported_bonus['parts']['추가예산']=extra_budget
        if royal:reported_bonus['parts']['왕권보정']=tier(s['countries']['조선']['central']['왕권'])
        reported_bonus['total']=our_bonus
        record={'id':event_id,'kind':'event','quarter':s['quarter_index'],'reporter_id':event['reporter_id'],'title':event['title'],
                'speech':event['result_speech'][outcome],'choice':choice_number,'adopted':actual['number'] if execution!='none' else None,
                'grade':outcome,'player_die':pd,'player_bonus':our_bonus,'player_final':player_final,
                'adjustment':adjustment, 'judgment_mode':'nonopposed' if nonopposed else 'baseline_opposed' if numbered else 'legacy_opposed', 'dc':dc, 'opponent':opponent,'opponents':opponents,'opponent_name':opponent_name,'margin':margin,
                'bonuses':reported_bonus,'opponent_bonuses':opponent_bonus,
                'competition_capacity_rule':'baseline-source-v1' if numbered else 'selected-only-v1' if event['type']=='policy_competition' else None,
                'cash_before':before_cash,'cash_after':s['cash'],'extra_budget':extra_budget,'extra_budget_cost':budget_cost,'changes':changes,'deferred':deferred}
        if relative_result is not None:record['relative_result']=relative_result
        if roleplay_dc is not None:record['roleplay_dc_review']=roleplay_dc
        apply_royal_outcome(s,outcome,changes,opposed=not nonopposed,basis=royal_basis,event=event)
        dependency('외교협력').on_resolution(s,event,record,SimpleNamespace(**globals()))
        dependency('외교사건').on_resolution(s,event,record)
        s['events'][event_id]['status']='resolved';s['results'].append(record)
    return atomic(state,'resolve:'+event_id,action)


def apply_royal_outcome(state,outcome,changes,*,opposed=False,basis=None,event=None):
    """직접 선택 최초 판정의 왕권 효과. 완료·자동 처리에서는 호출하지 않는다."""
    rule=(event or {}).get('royal_outcome_rule') or load('중앙성장규칙.json').get('royal_outcome',{})
    if rule.get('version',0)>=3:
        delta=rule['success_by_grade'].get(outcome,rule['failure_by_grade'].get(outcome,0))
    elif outcome in SUCCESS:delta=rule.get('success_by_grade',{}).get(outcome,rule.get('success',1))
    elif opposed:delta=rule.get('opposed_failure_by_grade',{}).get(outcome,rule.get('opposed_failure',-1))
    else:delta=rule.get('nonopposed_failure',0)
    if not delta:return
    scores=state['countries']['조선']['central'];before=num(scores['왕권'])
    if rule.get('mode')=='percent':delta=num(before if basis is None else basis)*num(delta)/100
    scores['왕권']=max(Decimal(0),before+num(delta))
    changes.append({'label':'직접 선택안 '+('성공' if outcome in SUCCESS else '실패')+' 왕권','before':before,'after':scores['왕권']})


def compatible_rules_hash(value):
    """명시된 개정 직전 공개본만 호환한다. 선택지 본문 해시는 별도로 검사한다."""
    return value==rules_hash() or (value in POLICY.get('compatible_published_hashes',[]) and POLICY.get('compatible_rule_signature')==compatibility_signature())


def freeze_start_capacities(bonus):
    """착수 보정에서 역량만 추출한다. 국정·파벌·왕권·예산·태도는 제외한다."""
    source=bonus['source_field_id']
    labels={field['name']+' 역량':fid for fid,field in (LINKS.PERSON_FIELDS if bonus['source_field_id'] in LINKS.PERSON_FIELDS else LINKS.FIELDS).items()}
    parts={name:value for name,value in bonus['parts'].items() if name in labels}
    # 구형 착수 기록의 출처 역량 표시는 구성ID를 이용해 한 번만 합산한다.
    automatic=set(bonus.get('automatic_modifier_ids',[]))
    legacy=[value for name,value in bonus['parts'].items() if any(name.endswith(' ['+ident+']') for ident in automatic)]
    source_name=LINKS.ALL_FIELDS[source]['name']+' 역량'
    require(not legacy or source_name not in parts,'출처 역량 중복 기록')
    if source_name not in parts:parts[source_name]=sum(legacy)
    fields=sorted(labels[name] for name in parts)
    expected=set(bonus.get('applied_capacity_field_ids',[source]))
    require(expected<=set(fields),'착수 적용 역량값 누락·현재값으로 대체 금지')
    return {'parts':parts,'excluded':[],'total':sum(parts.values()),'source_field_id':source,
            'applied_capacity_field_ids':fields,'automatic_modifier_ids':[],
            'applied_modifier_ids':[],'rule':'start-capacities'}


def completion_basis(s,choice):
    """공개 참고값. 실제 착수 때 적용한 역량 합계를 다시 고정 저장한다."""
    field=choice['component_spec']['field_id']
    bonus=basis(s,choice['basis'],[field],person_id=choice['proposer_id'],experience_field_ids=[field])
    return freeze_start_capacities(bonus)


def activate_completion_rule(state):
    """승인된 완료식 변경만 적용. 완료 결과·착수 비용/기간·선택·주사위는 보존."""
    def action(s):
        require(s.get('completion_rule_version')!=1,'이미 새 완료식 활성화됨')
        for project in s['projects'].values():
            if project['status']!='active':continue
            old={'bonus':copy.deepcopy(project['completion_bonus']),'rules_hash':project['rules_hash']}
            project.setdefault('rule_migrations',[]).append({'kind':'field-only-completion','previous':old,'quarter':s['quarter_index']})
            project['choice']['project_spec'].pop('completion_basis',None)
            project['completion_bonus']=completion_basis(s,project['choice'])
            project['rules_hash']=rules_hash()
        for event in s['events'].values():
            if event['status']!='published':continue
            require(digest({k:v for k,v in event.items() if k not in ('status','disclosure_hash')})==event['disclosure_hash'],'기공개 사건 변조·완료식 갱신 중단')
            for c in event['choices']:
                if c['mode']=='project':
                    c['project_spec'].pop('completion_basis',None)
                    event['completion_bonuses'][str(c['number'])]=completion_basis(s,c)
            event['rules_hash']=rules_hash()
            event['disclosure_hash']=digest({k:v for k,v in event.items() if k not in ('status','disclosure_hash')})
        s['completion_rule_version']=1
    return atomic(state,'activate-field-only-completion',action)


def register_public_facility(s,project):
    if project['status']!='completed':return
    entry=FINANCE.FACILITY.from_project(project,s['quarter_index'],participants(project['choice']))
    if entry is None:return
    registry=s.setdefault('public_facilities',{})
    existing=registry.get(entry['facility_id'])
    require(existing is None or existing['source_project_id']==project['id'],'공공시설ID 중복 등록')
    require(not any(f['source_project_id']==project['id'] and ident!=entry['facility_id'] for ident,f in registry.items()),'동일 사업 수입 중복 등록')
    if existing is None:
        if s.get('trade_facility_finance'):
            dependency('교역시설재정').facility_baseline(s,entry,project['choice']['project_spec']['public_facility'].get('usage_basis'))
        registry[entry['facility_id']]=entry
    FINANCE.FACILITY.validate_registry(registry)


def validate_completion_capacity(item):
    require(item.get('country')=='조선' and item.get('field_id') in LINKS.ALL_FIELDS,
            '완료 역량 국가·분야 오류')
    require(item.get('field_name')==LINKS.ALL_FIELDS[item['field_id']]['name'] and
            type(item.get('modifier')) is int and item['modifier']==1,
            '완료 제도 역량은 지정 분야 +1만 허용')
    require(item.get('category')=='institution' and text(item.get('name')) and
            text(item.get('basis')) and text(item.get('authorization')),
            '완료 제도 역량은 이름·실제 제도 근거·명시 승인 필요')


def activate_completion_capacity(s, project_id, changes):
    project=s['projects'][project_id]
    item=project['choice']['project_spec'].get('completion_capacity')
    if item is None or project['status']!='completed':return
    validate_completion_capacity(item)
    ident=project_id+':completion-capacity'
    if any(m['id']==ident for m in s['modifiers']):return
    s['modifiers'].append(dict(id=ident, country=item['country'],
        field_id=item['field_id'], field_name=item['field_name'],
        name=item['name'], modifier=item['modifier'], sign='positive',
        kind='institution', category='institution', category_basis=item['basis'],
        scope=item['field_name']+' 분야 전체', condition=None,
        no_double_counting='동일 사업 완료시 1회·초등급 경험과 별개',
        status='실제 제도 정착 완료', source=project_id))
    changes.append(dict(label='완료 제도 보정치 등록',name=item['name'],
        field_id=item['field_id'],field_name=item['field_name'],modifier=item['modifier']))


def activate_facility_modifiers(s, project_id, changes):
    project=s['projects'][project_id]
    activate_completion_capacity(s, project_id, changes)
    for reservation in s.get('facility_modifier_reservations',[]):
        if reservation['project_id']!=project_id or reservation['status']!='pending':continue
        if project['status']=='failed':
            reservation['status']='failed'
            continue
        if project['status']!='completed':continue
        item=copy.deepcopy(reservation['modifier'])
        require(not any(m['id']==item['id'] for m in s['modifiers']),'시설 보정치 중복등록')
        s['modifiers'].append(item)
        reservation['status']='activated'
        reservation['activated_quarter']=s['quarter_index']
        changes.append({'label':'시설 보정치 등록','name':item['name'],'field_name':item['field_name'],'modifier':item['modifier']})
    register_public_facility(s,project)


def finish_delayed_projects(s):
    """정해진 분기 시작에 준공 또는 목표 보완 완료. 재추첨·추가 성장·경험·지출 없음."""
    for pid,p in s['projects'].items():
        if p['status']!='delayed' or p['auto_complete_quarter']>s['quarter_index']:continue
        spec=p['choice']['project_spec']
        kind=spec['project_type']
        require(kind in COMPLETION_POLICY['auto_complete_types'],'자동 완료 사업 유형 오류')
        changes=[];deferred=[]
        for effect in spec['completion_effects_by_grade']['성공']:
            if kind=='objective' and effect['kind'] in ('cash','attitude'):continue
            require(effect['kind'] not in ('cash','attitude'),'자동 준공 추가 비용/보상 금지')
            change_direct(s,effect,changes,deferred)
        p['status']='completed';p['completed_quarter']=s['quarter_index']
        dependency('군사자산').deliver(s,p,p['completion_grade'],changes,automatic=True)
        dependency('육군훈련').receive(s,p,p['completion_grade'],changes,SimpleNamespace(**globals()),automatic=True)
        dependency('군역시범').complete(s,p,'성공',changes,SimpleNamespace(**globals()))
        activate_facility_modifiers(s,pid,changes)
        if kind=='objective':dependency('외교협력').on_completion(s,p,'성공',changes,SimpleNamespace(**globals()))
        s['results'].append({'id':pid+':automatic','project_id':pid,'kind':'completion',
            'quarter':s['quarter_index'],'reporter_id':p['reporter_id'],'title':p['title'],
            'speech':('미진한 업무를 보완하여 정한 사업 목표를 달성하였사옵니다.' if kind=='objective' else '미진한 공정을 마무리하여 시설을 사용할 수 있게 되었사옵니다.'),
            'grade':p['completion_grade'],'status':'completed','automatic':True,
            'project_type':kind,'changes':changes,'deferred':deferred})


def activate_project_types(state,*,choice_types=None,project_types=None,restore_projects=None):
    """기존 사업은 명시 매핑으로 분류. 요청한 실패 구축사업만 등급/주사위 보존하여 이관."""
    def action(s):
        require(not s.get('project_types_version'),'이미 사업 유형 이관됨')
        choices=choice_types or {};projects=project_types or {}
        for pid,p in (restore_projects or {}).items():
            require(pid not in s['projects'] and s.get('completed_assets',{}).get(pid,{}).get('status')=='failed','실패 보관사업만 복원 가능')
            require(p['id']==pid and p['status']=='failed' and projects.get(pid)=='construction','복원 대상/유형 불일치')
            s['projects'][pid]=copy.deepcopy(p);del s['completed_assets'][pid]
        for event in list(s['events'].values())+s.get('event_drafts',[]):
            published=event.get('status')=='published'
            if published:require(event['disclosure_hash']==digest({k:v for k,v in event.items() if k not in ('status','disclosure_hash')}),'기공개 사건 변조')
            for c in event.get('choices',[]):
                if c['mode']!='project':continue
                kind=choices.get(event['id'],{}).get(str(c['number']))
                require(kind in PROJECT_TYPES,'기존 선택지 유형 매핑 누락')
                c['project_spec']['project_type']=kind
                if published:c['disclosure']=disclose_choice(s,c)
            if published:event['disclosure_hash']=digest({k:v for k,v in event.items() if k not in ('status','disclosure_hash')})
        for pid,p in s['projects'].items():
            kind=projects.get(pid)
            require(kind in PROJECT_TYPES,'기존 사업 유형 매핑 누락')
            p['choice']['project_spec']['project_type']=kind
            if p['status']=='failed' and kind=='construction':
                record=next((n['record'] for n in s.get('completion_reports',[]) if n['record']['id']==pid),None)
                require(record is not None and record['grade']==p['completion_grade'],'기존 완료 판정 근거 필요')
                require(not record['changes'] and not record['deferred'],'기존 수치 효과가 있는 사업은 별도 이관 필요')
                p['status']='delayed';p['auto_complete_quarter']=record['quarter']+COMPLETION_DELAYS[p['completion_grade']]
                # 원래 실패 판정과 주사위는 보존하고 처리 의미만 지연으로 명시한다.
                record['status']='delayed';record['project_type']='construction';record['auto_complete_quarter']=p['auto_complete_quarter']
                for reservation in s.get('facility_modifier_reservations',[]):
                    if reservation['project_id']==pid and reservation['status']=='failed':reservation['status']='pending'
        s['project_types_version']=1
        finish_delayed_projects(s)
    return atomic(state,'activate-project-types',action)


def complete_due_projects(s):
    """턴 시작의 사본 안에서 만기 사업을 먼저 판정한다. 생성·공개 전에 1회만 처리."""
    due=sorted((p['due'],pid) for pid,p in s['projects'].items()
               if p['status']=='active' and p['due']<=s['quarter_index'])
    for _,pid in due:
        complete_project_inplace(s,pid)


def complete_project_inplace(s,project_id):
    require(s['phase']=='open','진행 중 분기 필요')
    p=s['projects'][project_id]
    require(p['status']=='active' and p['due']<=s['quarter_index'],'미완료시점/이미정산 사업')
    require(compatible_rules_hash(p['rules_hash']),'착수 이후 완료 규정 변경·저장조건 재검수 필요')
    bonus=copy.deepcopy(p['completion_bonus'])
    require(bonus.get('rule')=='start-capacities','착수 역량 스냅샷 이관 필요')
    require(bonus['total']==sum(bonus['parts'].values()),'착수 역량 합계 오류')
    relative_result=None
    if p.get('relative_rule'):
        relative_result=dependency('상대판정').complete(s,p,SimpleNamespace(**globals()))
        d=relative_result['draw'];final=margin=relative_result['z'];outcome=relative_result['grade']
    else:
        d=roll(s,project_id+':completion',20);final=d+bonus['total'];margin=final-p['completion_dc'];outcome=grade(margin,False)
    p['completion_bonus']=copy.deepcopy(bonus)
    changes=[];deferred=[];c=p['choice']
    # 완료 직접효과와 착수 직접효과를 구분하여 같은 현금/피해를 두 번 지급하지 않는다.
    kind=c['project_spec'].get('project_type')
    require(kind in PROJECT_TYPES,'장기사업 유형 이관 필요')
    delayed=kind in COMPLETION_POLICY['auto_complete_types'] and outcome not in SUCCESS
    if not delayed or (kind=='objective' and COMPLETION_POLICY['objective_failure_growth']):
        for e in c['project_spec']['completion_effects_by_grade'][outcome]:change_direct(s,e,changes,deferred)
        apply_growth(s,c,outcome,project_id+':completion',changes,deferred)
    register_component(s,c,outcome,project_id+':completion',changes)
    p['status']='delayed' if delayed else 'completed' if outcome in SUCCESS else 'failed';p['completion_grade']=outcome
    if delayed:
        p['remediation_rule_version']=COMPLETION_POLICY['version']
        if kind=='construction' and c['growth_targets']:s['opportunities'].append({'opportunity_id':project_id+':completion','quarter':s['quarter_index'],'grade':outcome,'stage':'completion','targets':copy.deepcopy(c['growth_targets'])})
        p['auto_complete_quarter']=s['quarter_index']+COMPLETION_DELAYS[outcome]
        changes.append({'label':('보완 지연·추가 보상 없음' if kind=='objective' else '준공 지연·성장률 없음'),'due':p['auto_complete_quarter']})
    if p['status']=='completed':
        dependency('군사자산').deliver(s,p,outcome,changes)
        dependency('육군훈련').receive(s,p,outcome,changes,SimpleNamespace(**globals()))
        dependency('군역시범').complete(s,p,outcome,changes,SimpleNamespace(**globals()))
    dependency('외교협력').on_completion(s,p,outcome,changes,SimpleNamespace(**globals()))
    activate_facility_modifiers(s,project_id,changes)
    s['results'].append({'id':project_id,'kind':'completion','quarter':s['quarter_index'],'reporter_id':p['reporter_id'],'title':p['title'],
                         'speech':c['project_spec']['result_speech'][outcome],'grade':outcome,'die':d,'bonus':bonus,'dc':p['completion_dc'],
                         'project_type':kind,'auto_complete_quarter':p.get('auto_complete_quarter'),'margin':margin,'final':final,'status':p['status'],'changes':changes,'deferred':deferred})
    if relative_result is not None:s['results'][-1]['relative_result']=relative_result


def complete_project(state,project_id,*,condition_met=True,reason='만기 완료 판정'):
    # 수동 명령은 미처리 사업 복구용으로 유지. 구형 확인 인자는 판정에 사용하지 않는다.
    return atomic(state,'complete:'+project_id,lambda s:complete_project_inplace(s,project_id))


def close_quarter(state):
    def action(s):
        require(s['phase']=='open','편성/분기 단계 오류')
        expected=SPECIAL.expected_slots(s)
        events=[e for e in s['events'].values() if e['quarter']==s['quarter_index']]
        require(not any(d['quarter']==s['quarter_index'] for d in s.get('event_drafts',[])),'미완성 초안은 명시 이월/취소 후 종료')
        require(len(events)==expected and all(e['status']=='resolved' for e in events),'공개/판정 누락 사건')
        require(not any(p['status']=='active' and p['due']<=s['quarter_index'] for p in s['projects'].values()),'장기 완료검증 누락')
        require(not s['active_wars'],'전비/전쟁 처리 미연결 상태로 분기 종료 불가')
        q=s['quarter_index'];year,_=period(s)
        require(s['quarter_opening'] is not None,'분기 시작 점수 누락')
        for country,nodes in s['quarter_opening'].items():
            if country!='조선' and dependency('외국십년정산').active(s):continue
            require(set(nodes)==set(s['countries'][country]['nodes']),'분기중영토이관은소유시점/누적성장처리필요·자동정산불가')
            for ident,scores in nodes.items():
                for field,value in scores.items():
                    rate=active_rate(s,country,ident,field,q)
                    token=canonical([year,country,ident,field]);entry=s['growth_accrual'].setdefault(token,{'quarters':[],'delta':Decimal(0)})
                    require(q not in entry['quarters'],'분기 성장 노출 중복')
                    with localcontext() as ctx:
                        ctx.prec=40;delta=num(value)*rate/4
                    entry['delta']=num(entry['delta'])+delta;entry['quarters'].append(q)
                    s['growth_audit'].append({'year':year,'quarter':q,'country':country,'node_id':ident,'field':field,'opening_score':value,'annual_rate':rate,'accrued':delta})
        dependency('교역시설재정').accrue(s)
        accrue_central(s,q,year)
        dependency('외국십년정산').record_quarter(s,q,SimpleNamespace(**globals()))
        dependency('인구계산').accrue(s)
        SPECIAL.finish_quarter(s)
        s['quarter_index']+=1;s['phase']='ready';s['quarter_opening']=None;s['central_opening']=None
    return atomic(state,'close',action)


def opportunity_review(s):
    output=[]
    for ident in s['countries']['조선']['nodes']:
        for field in LOCAL:
            offered={r['event_id'] for r in s['offered_opportunities'] if r['country']=='조선' and r.get('node_id')==ident and r['score']==field}
            actual=[r for r in s['opportunities'] if any(t['country']=='조선' and t.get('node_id')==ident and t['score']==field for t in r['targets'])]
            selected=[r for r in s['selected_opportunities'] if r['stage']=='immediate' and any(t['country']=='조선' and t.get('node_id')==ident and t['score']==field for t in r['targets'])]
            prior=s.get('opportunity_counts',{}).get(ident+'|'+field,{})
            output.append({'node_id':ident,'field':field,'offered':prior.get('offered',0)+len(offered),'selected':prior.get('selected',0)+len(selected),'executed':prior.get('executed',0)+len(actual),'successes':prior.get('successes',0)+sum(r['grade'] in SUCCESS for r in actual)})
    return sorted(output,key=lambda r:(r['offered'],r['executed'],r['node_id'],r['field']))


def safe_path(path):
    p=Path(path)
    require(p.name!='왕실.md' and p.resolve().name!='왕실.md','보호 파일 접근 금지')
    return p


def save_state(path,state,expected_revision=None):
    p=safe_path(path);p.parent.mkdir(parents=True,exist_ok=True)
    valid_state(state)
    if p.exists():
        current=json.loads(p.read_text())
        require(expected_revision is not None and current['revision']==expected_revision,'원장 동시변경/초기화 덮어쓰기 금지')
    else:require(expected_revision is None,'기존 원장 누락')
    compacted=dependency('기록보관').compact(state,p.parent)
    valid_state(compacted)
    with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=p.parent,delete=False) as f:
        temp=Path(f.name)
        try:
            json.dump(compacted,f,ensure_ascii=False,indent=2,default=str);f.write('\n');f.flush();os.fsync(f.fileno())
        except BaseException:temp.unlink(missing_ok=True);raise
    try:os.replace(temp,p)
    except BaseException:temp.unlink(missing_ok=True);raise
    state.clear();state.update(compacted)


def read_state(path):
    s=json.loads(safe_path(path).read_text());valid_state(s);return s


def main():
    parser=argparse.ArgumentParser(description='새게임5 표준운영·명령은 해당 단계만 수행')
    parser.add_argument('--state',default=str(ROOT/'실행원장.json'))
    parser.add_argument('command',choices=['init','status','begin','plan','publish','resolve','complete','close','render','scoreboard','opportunities','refresh','finalize-output','verify','deliver','request-modifier','backup-verify','activate-population','activate-population-calculation','population-policy','end-population-policy','activate-central','activate-completion','compact-history','history-query','draft-capacity-review','check-capacity-review','batch-stage','draft-event','check-event-design','check-event-draft','generate-outcomes','inspect-plan','inspect-event','inspect-result','inspect-capacities','activate-project-types','authorize-project-overdraft','begin-roleplay-dc','finalize-roleplay-dc','prepare-free-action','defer-free-action','prepare-start','prepare-policy','prepare-opposition','freeze-situation','draw-response-fields','block-generation','draw-core-opportunity','generation-context','review-event-concept','inspect-diplomacy','confirm-diplomacy-profile','activate-diplomacy-events','draw-diplomatic-event','activate-person-fields','revise-political-opposition','update-political-issue','activate-army-training','army-deployment','activate-trade-finance','remove-difficulty-growth','activate-treaty-presence','activate-royal-policy','activate-foreign-decennial'])
    parser.add_argument('--candidate-body',help='deliver 원문과 문자 단위 비교할 UTF-8 파일');parser.add_argument('--input');parser.add_argument('--event');parser.add_argument('--choice',type=int);parser.add_argument('--extra-budget',type=int,default=0);parser.add_argument('--royal',action='store_true');parser.add_argument('--project')
    parser.add_argument('--year',type=int);parser.add_argument('--quarter',type=int);parser.add_argument('--country',default='조선')
    parser.add_argument('--defer-output',action='store_true',help='원장 저장·검수는 유지하고 출력 파일 갱신만 작업 끝으로 미룸')
    args=parser.parse_args();p=safe_path(args.state)
    deferred_commands={'init','begin','plan','publish','resolve','complete','close','request-modifier','activate-population','activate-population-calculation','population-policy','end-population-policy','activate-central','activate-completion','compact-history','batch-stage','activate-project-types','authorize-project-overdraft','begin-roleplay-dc','finalize-roleplay-dc','prepare-free-action','defer-free-action','prepare-start','prepare-policy','prepare-opposition','freeze-situation','draw-response-fields','block-generation','draw-core-opportunity','review-event-concept','confirm-diplomacy-profile','activate-diplomacy-events','draw-diplomatic-event','activate-person-fields'}
    deferred_commands.update(('revise-political-opposition','update-political-issue','activate-army-training','army-deployment','activate-trade-finance','remove-difficulty-growth','activate-treaty-presence','activate-royal-policy','activate-foreign-decennial'))
    require(not args.defer_output or args.command in deferred_commands,'--defer-output은 원장 변경 명령에서만 사용 가능')
    if args.command=='backup-verify':
        # Git 백업 확인은 원장/출력 조회·원장 잠금 없이 수행한다.
        print(json.dumps(dependency('백업검수').verify(ROOT.parent),ensure_ascii=False));return
    import fcntl
    lock=p.with_suffix(p.suffix+'.lock')
    with lock.open('a') as handle:
        fcntl.flock(handle,fcntl.LOCK_EX)
        if args.command=='history-query':
            require(args.event is not None,'history-query에는 --event 필요·분기 전체 출력 금지')
            segments=dependency('기록보관').read_quarter(p.parent,args.year,args.quarter)
            print(json.dumps(dependency('운영조회').history_view(segments,args.event),ensure_ascii=False,indent=2));return
        if args.command=='init':
            require(not p.exists(),'기존 원장 초기화 금지');state=fresh_state()
            state=dependency('인물분야').activate(state,{'player_text':'확정된43명·43분야 시작 설정 적용'},SimpleNamespace(**globals()))
            state=atomic(state,'activate-trade-finance',lambda s:dependency('교역시설재정').activate(s,{'player_text':'신규 게임 관세·시설 이용량 재정 기본 적용'}))
            save_state(p,state)
        else:
            state=read_state(p);before=state['revision']
            if args.command=='begin' and not state['started'] and not dependency('인물분야').active(state):
                state=dependency('인물분야').activate(state,{'player_text':'확정된43분야로 새 게임 첫 분기 준비'},SimpleNamespace(**globals()))
            payload=json.loads(safe_path(args.input).read_text()) if args.input else None
            if args.command=='generation-context':
                print(json.dumps(dependency('사건반복검수').context(state),ensure_ascii=False,indent=2));return
            if args.command in ('draft-capacity-review','check-capacity-review'):
                view=dependency('역량요청검토').review(state,payload,SimpleNamespace(**globals()),final=args.command=='check-capacity-review')
                print(json.dumps(view,ensure_ascii=False,indent=2,default=str));return
            if args.command=='generate-outcomes':
                require(payload is not None,'--input 사건 또는 입력틀 파일 필요')
                generated=copy.deepcopy(payload)
                wrapped='draft_version' in generated
                body=generated['payload'] if wrapped else generated
                expanded=dependency('표준성과표').expand(body,SimpleNamespace(**globals()),state)
                if wrapped:
                    generated['payload']=expanded
                    generated['missing']=dependency('사건입력틀').missing(expanded)
                else:generated=expanded
                print(json.dumps(generated,ensure_ascii=False,indent=2,default=str));return
            if args.command=='check-event-design':
                require(payload is not None,'--input 설계 초안 필요')
                view=dependency('사건설계검수').check(state,payload,SimpleNamespace(**globals()))
                print(json.dumps(view,ensure_ascii=False,indent=2,default=str))
                if not view['valid']:raise SystemExit(1)
                return
            if args.command in ('draft-event','check-event-draft'):
                drafting=dependency('사건입력틀');api=SimpleNamespace(**globals())
                if args.command=='draft-event':
                    view=drafting.build(state,args.event,api)
                else:
                    require(payload is not None,'--input 입력틀 파일 필요')
                    command=payload['command']
                    if command=='publish':publish_event(state,payload)
                    elif command=='review-event-concept':dependency('사건반복검수').review(state,drafting.unwrap(state,payload,command,api),api)
                    elif command=='prepare-free-action':prepare_free_action(state,drafting.unwrap(state,payload,command,api))
                    else:
                        prepared=drafting.unwrap(state,payload,command,api)
                        dependency('사건생성절차').freeze(state,prepared,api)
                    view={'valid':True,'command':command,'state_changed':False}
                print(json.dumps(view,ensure_ascii=False,indent=2,default=str));return
            if payload and args.command in ('freeze-situation','review-event-concept'):
                payload=dependency('사건입력틀').unwrap(state,payload,args.command,SimpleNamespace(**globals()))
            if payload and args.command=='prepare-free-action':
                payload=dependency('사건입력틀').unwrap(state,payload,args.command,SimpleNamespace(**globals()))
            if args.command.startswith('inspect-'):
                query=dependency('운영조회')
                if args.command=='inspect-plan':view=query.plan_view(state)
                elif args.command=='inspect-event':view=query.event_view(state,args.event,args.choice)
                elif args.command=='inspect-result':view=query.result_view(state,args.event)
                elif args.command=='inspect-diplomacy':view=dependency('외교사건').preview(state,None if args.country=='조선' else args.country)
                else:view=query.capacities_view(state,args.country)
                print(json.dumps(view,ensure_ascii=False,indent=2,default=str));return
            elif args.command in ('begin-roleplay-dc','finalize-roleplay-dc'):
                require(payload is not None,'--input 역할극 쟁점 검토 필요')
                state=dependency('역할극난이도').review(state,payload,SimpleNamespace(**globals()),final=args.command=='finalize-roleplay-dc')
                print(json.dumps(state['roleplay_dc_reviews'][payload['event_id']],ensure_ascii=False,indent=2))
            elif args.command=='confirm-diplomacy-profile':state=dependency('외교사건').update(state,payload,SimpleNamespace(**globals()))
            elif args.command=='activate-diplomacy-events':state=dependency('외교사건').activate(state,payload,SimpleNamespace(**globals()))
            elif args.command=='review-event-concept':state=dependency('사건반복검수').review(state,payload,SimpleNamespace(**globals()))
            elif args.command=='draw-diplomatic-event':state=dependency('외교사건').draw(state,payload,SimpleNamespace(**globals()))
            elif args.command=='activate-person-fields':state=dependency('인물분야').activate(state,payload,SimpleNamespace(**globals()))
            elif args.command=='activate-population-calculation':state=atomic(state,args.command,lambda s:dependency('인구계산').activate(s))
            elif args.command=='end-population-policy':state=atomic(state,args.command,lambda s:dependency('인구계산').end_policy(s,payload['id']))
            elif args.command=='population-policy':state=atomic(state,args.command,lambda s:dependency('인구계산').add_policy(s,payload))
            elif args.command=='activate-population':state=atomic(state,'activate-population',lambda s:dependency('인구계산').initialize(s,load('1836거점추정.json')))
            elif args.command=='activate-project-types':state=activate_project_types(state,**(payload or {}))
            elif args.command=='compact-history':state=atomic(state,'compact-history',lambda s:None)
            elif args.command=='activate-completion':state=activate_completion_rule(state)
            elif args.command=='activate-foreign-decennial':state=atomic(state,'activate-foreign-decennial-growth',lambda v:dependency('외국십년정산').activate(v,SimpleNamespace(**globals())))
            elif args.command=='activate-central':state=activate_central_growth(state)
            elif args.command=='activate-royal-policy':state=dependency('왕권정책').activate(state,SimpleNamespace(**globals()))
            elif args.command=='request-modifier':state=request_modifier(state,payload)
            elif args.command=='begin':state=begin_quarter(state)
            elif args.command=='plan':state=plan_quarter(state,payload)
            elif args.command=='batch-stage':state=dependency('단계일괄처리').run(state,payload,SimpleNamespace(**globals()))
            elif args.command=='publish':state=publish_event(state,payload)
            elif args.command in ('freeze-situation','draw-response-fields','block-generation','draw-core-opportunity'):
                method={'draw-core-opportunity':'draw_opportunity','freeze-situation':'freeze','draw-response-fields':'draw_responses','block-generation':'block'}[args.command]
                state=getattr(dependency('사건생성절차'),method)(state,payload,SimpleNamespace(**globals()))
            elif args.command=='prepare-start':state=dependency('장기착수').prepare(state,payload,SimpleNamespace(**globals()))
            elif args.command=='authorize-project-overdraft':state=authorize_project_overdraft(state,payload)
            elif args.command=='prepare-free-action':state=prepare_free_action(state,payload)
            elif args.command=='activate-army-training':state=atomic(state,'activate-army-training',lambda s:dependency('육군훈련').activate(s))
            elif args.command=='activate-treaty-presence':state=dependency('외교협력').activate_treaty_presence(state,payload,SimpleNamespace(**globals()))
            elif args.command=='remove-difficulty-growth':state=dependency('과업보상').remove_difficulty_rewards(state,payload,SimpleNamespace(**globals()))
            elif args.command=='activate-trade-finance':state=atomic(state,args.command,lambda s:dependency('교역시설재정').activate(s,payload))
            elif args.command=='army-deployment':state=atomic(state,'army-deployment',lambda s:dependency('육군훈련').deployment(s,payload))
            elif args.command=='revise-political-opposition':state=dependency('정치사건').revise_opposition(state,payload,SimpleNamespace(**globals()))
            elif args.command=='update-political-issue':state=dependency('정치사건').update_issue(state,payload,SimpleNamespace(**globals()))
            elif args.command=='defer-free-action':state=defer_free_action(state,payload)
            elif args.command=='prepare-policy':state=prepare_policy(state,payload)
            elif args.command=='prepare-opposition':state=prepare_opposition(state,payload)
            elif args.command=='resolve':state=resolve_event(state,args.event,args.choice,extra_budget=args.extra_budget,royal=args.royal)
            elif args.command=='complete':state=complete_project(state,args.project,**(payload or {}))
            elif args.command=='close':state=close_quarter(state)
            elif args.command=='deliver':
                import sys
                candidate=safe_path(args.candidate_body).read_bytes().decode('utf-8') if args.candidate_body else None
                sys.stdout.write(dependency('표준출력').deliver_report(state,p.parent,candidate,event_ids=[args.event] if args.event else None));return
            elif args.command=='verify':
                dependency('표준출력').verify_views(state,p.parent)
                print('원장·국가합계·보고/점수표 버전 검수 통과');return
            elif args.command=='status':
                print(json.dumps({'quarter_index':state['quarter_index'],'period':period(state),'phase':state['phase'],'revision':state['revision'],'cash':state['cash']},ensure_ascii=False,default=str));return
            elif args.command in ('refresh','finalize-output'):
                dependency('표준출력').write_views(state,p.parent)
                if args.command=='finalize-output':
                    dependency('표준출력').verify_views(state,p.parent)
                    print(json.dumps({'revision':state['revision'],'output_status':'verified','state_changed':False},ensure_ascii=False))
                return
            elif args.command=='opportunities':print(json.dumps(opportunity_review(state),ensure_ascii=False,indent=2));return
            elif args.command in ('render','scoreboard'):
                renderer=dependency('표준출력');print(renderer.render_report(state) if args.command=='render' else renderer.render_scoreboard(state));return
            if state['revision']!=before:save_state(p,state,before)
        if not args.defer_output:
            try:dependency('표준출력').write_views(state,p.parent)
            except Exception as exc:
                raise RuntimeError('원장 저장 완료·출력 갱신 실패. 판정을 재실행하지 말고 finalize-output으로 복구하세요.') from exc
        print(json.dumps({'output_status':'deferred' if args.defer_output else 'updated','output_notice':'원장 저장 완료·출력 갱신 대기·마지막에 finalize-output 필요' if args.defer_output else '출력 갱신 완료','quarter_index':state['quarter_index'],'period':period(state),'phase':state['phase'],'revision':state['revision'],'cash':state['cash'],'schedule':state['schedule'],'due_projects':[p['id'] for p in state['projects'].values() if p['status']=='active' and p['due']<=state['quarter_index']]},ensure_ascii=False,default=str))


if __name__=='__main__':main()

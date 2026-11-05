"""등급별 실제 인원·훈련 예약. 구형 공개 사업은 기존 군사자산 경로 보존."""
import json
from decimal import Decimal as D
from pathlib import Path

RULE=json.loads(Path(__file__).with_name('육군훈련규칙.json').read_text())

def require(ok, message):
    if not ok: raise ValueError(message)

def spec(choice): return choice.get('army_action')

def activate(s):
    require(not s['army'].get('training_version'), '육군 등급 이미 활성')
    army=s['army'];army['training_version']=1
    army['cohorts']={'legacy':dict(id='legacy',name='기존 육군',grade='상비군',quantity=army['personnel'],origin_node_id=None,deployed=False)}
    army['pending_recruits']={}
    army['migration_quarter']=s['quarter_index']

def terms(s, a):
    operation=a['operation']
    require(operation in ('recruit','train','special'),'육군 모집/승급/특임군 양성만 지원')
    if operation=='train':
        source=s['army']['cohorts'][a['cohort_id']]
        require(source['grade'] in RULE['train'],'승급 가능한 단계 아님')
        rule=RULE['train'][source['grade']]
    else:rule=RULE[operation]
    return D(a['quantity'])/10000*D(rule['cash_per_10000']),rule['duration'],rule['target']

def validate(s,c,engine):
    a=spec(c)
    if not a:return
    require(s['army'].get('training_version')==1,'육군 등급 활성화 필요')
    require(type(a.get('quantity')) is int and a['quantity']>0,'훈련 인원은 양의 정수')
    require(c['effect_review']['primary']=='military_asset' and not c['effect_review'].get('secondary'),'독립 군사 효과 필요')
    require(not c['growth_targets'] and not c.get('project_spec',{}).get('military_asset'),'군사 효과·구형 자산 중복 금지')
    require(not any(rows for table in (c['effects_by_grade'],c.get('project_spec',{}).get('completion_effects_by_grade',{})) for rows in table.values()),'훈련에 별도 직접효과 중복 금지')
    cost,duration,target=terms(s,a)
    cost*=D(str(c.get('economy_multiplier','1')))  # 공개 때 고정한 경제배율을 검수에도 동일 적용
    require(D(str(c['cash_cost']))==cost,'육군 확정 인원 비례 비용 불일치')
    require(engine.participants(c)==1,'인원 비용·기간 거점 배수 금지')
    if a['operation']=='train':
        source=s['army']['cohorts'][a['cohort_id']]
        require(not source.get('training_project') and not source['deployed'] and source['quantity']>=a['quantity'],'훈련 대상 중복 예약/출전 중/인원 부족')
    else:
        require(s.get('population_calculation'),'모집은 인구 복무 한도 활성 필요')
        require(a.get('origin_node_id') in s['countries']['조선']['nodes'],'모집 출신 거점 필요')
        require(engine.dependency('인구계산').available(s,a['origin_node_id'])>=a['quantity']*2,'최대2배 모집 인구 한도 부족')
    if duration:
        p=c['project_spec']
        require(c['mode']=='project' and p['project_type']=='construction','훈련은 장기 구축형')
        require(all(D(str(v))==cost for v in p['cash'].values()) and all(v==duration for v in p['duration'].values()),'훈련 확정 비용·기간 필요')
        require(all(c['execution_by_grade'][g]=='none' for g in RULE['failure_delay']),'장기 착수 실패는 미착수')
    else:
        require(c['mode']=='immediate' and all(v=='choice' for v in c['execution_by_grade'].values()),'즉시 징집은 실패에도 모집·지연 집행 필요')
    # 별도 병종·교관/훈련장 수용 한도 없음.

def reserve(s,p,engine):
    a=spec(p['choice'])
    if not a:return
    validate(s,p['choice'],engine)
    require(not p.get('army_reserved'),'육군 훈련 중복 예약')
    if a['operation']=='train':
        cohorts=s['army']['cohorts'];source=cohorts[a['cohort_id']]
        ident=p['id']+':cohort'
        require(ident not in cohorts,'훈련대 ID 중복')
        cohorts[ident]={**source,'id':ident,'name':p['title'],'quantity':a['quantity'],'training_project':p['id']}
        source['quantity']-=a['quantity']
        p['army_cohort_id']=ident
    else:
        engine.dependency('인구계산').reserve(s,p['id'],a['origin_node_id'],a['quantity']*2)
    p['army_reserved']=True

def receive(s,p,grade,changes,engine,automatic=False):
    a=spec(p['choice'])
    if not a:return
    require(p.get('army_reserved') and not p.get('army_received'),'육군 예약 누락/중복 인수')
    # 훈련은 한 단계·고정 인원, 신규 양성만 최대2배.
    if a['operation']=='train':
        cohort=s['army']['cohorts'][p['army_cohort_id']]
        target=RULE['train'][cohort['grade']]['target'];quantity=cohort['quantity']
        cohort['grade']=target;cohort.pop('training_project')
    else:
        target=RULE[a['operation']]['target']
        quantity=a['quantity']*(1 if automatic else RULE['quantity_multiplier'][grade])
        engine.dependency('인구계산').receive(s,p['id'],quantity)
        ident=p['id']+':cohort'
        s['army']['cohorts'][ident]=dict(id=ident,name=p['title'],grade=target,quantity=quantity,origin_node_id=a['origin_node_id'],deployed=False)
        s['army']['personnel']+=quantity
        s['army']['division_equivalents']=D(s['army']['personnel'])/10000
    p['army_received']=True
    changes.append(dict(label='육군 훈련 인수',name=p['title'],grade=target,amount=quantity))

def recruit(s,c,event_id,grade,changes,engine):
    if not spec(c) or spec(c)['operation']!='recruit':return
    ident=event_id+':recruit'
    p=dict(id=ident,title=c['title'],choice=c,reporter_id=c['proposer_id'],started=s['quarter_index'],completion_grade=grade)
    reserve(s,p,engine)
    if grade in RULE['failure_delay']:
        p['due']=s['quarter_index']+RULE['failure_delay'][grade]
        s['army']['pending_recruits'][ident]=p
        changes.append(dict(label='즉시 징집 지연',name=c['title'],due=p['due']))
    else:receive(s,p,grade,changes,engine)

def begin(s,engine):
    if not s['army'].get('training_version'):return
    q=s['quarter_index']
    for p in s['projects'].values():
        a=spec(p['choice'])
        if not a or a['operation']!='train' or p['status'] not in ('active','delayed'):continue
        cohort=s['army']['cohorts'][p['army_cohort_id']]
        if q-1 in cohort.get('deployment_quarters',[]):
            key='due' if p['status']=='active' else 'auto_complete_quarter'
            p[key]+=1;p['training_paused_quarters']=p.get('training_paused_quarters',0)+1
        if cohort['deployed'] and q not in cohort.setdefault('deployment_quarters',[]):cohort['deployment_quarters'].append(q)
    for ident,p in list(s['army']['pending_recruits'].items()):
        if p['due']>q:continue
        changes=[];receive(s,p,p['completion_grade'],changes,engine,automatic=True)
        s['results'].append(dict(id=ident+':automatic',kind='completion',project_id=ident,quarter=q,reporter_id=p['reporter_id'],title=p['title'],grade=p['completion_grade'],status='completed',automatic=True,speech='모집 지연을 보완하여 예정 인원을 확보하였사옵니다.',changes=changes,deferred=[]))
        del s['army']['pending_recruits'][ident]

def deployment(s,payload):
    cohort=s['army']['cohorts'][payload['cohort_id']]
    require(type(payload['deployed']) is bool and payload.get('basis'),'출전 여부·근거 필요')
    cohort['deployed']=payload['deployed']
    if cohort['deployed']:
        quarters=cohort.setdefault('deployment_quarters',[])
        if s['quarter_index'] not in quarters:quarters.append(s['quarter_index'])

def totals(army,deployed_only=False):
    rows={name:0 for name in RULE['grades']}
    for c in army.get('cohorts',{}).values():
        if not deployed_only or c['deployed']:rows[c['grade']]+=c['quantity']
    return rows

def effective(counts):return sum((D(n)*D(RULE['grades'][g]['multiplier']) for g,n in counts.items()),D(0))

def annual_cost(counts,war=False):
    key='war_basis_per_10000' if war else 'annual_upkeep_per_10000'
    require(set(counts)<=set(RULE['grades']),'육군 등급 오류')
    require(all(type(n) is int and n>=0 for n in counts.values()),'실제 인원은 비음수 정수')
    return sum((D(n)/10000*D(RULE['grades'][g][key]) for g,n in counts.items()),D(0))

def validate_state(s):
    army=s['army']
    if not army.get('training_version'):return
    require(sum(totals(army).values())==army['personnel'],'육군 등급별 인원·전체 인원 불일치')
    for ident,c in army['cohorts'].items():
        require(c['id']==ident and c['grade'] in RULE['grades'] and type(c['quantity']) is int and c['quantity']>=0 and type(c['deployed']) is bool,'육군 편성 오류')
        if c.get('training_project'):
            p=s['projects'][c['training_project']]
            require(p['status'] in ('active','delayed') and p['army_cohort_id']==ident,'훈련 예약 연결 오류')
    for p in army['pending_recruits'].values():
        require(p['id'] in s['population_calculation']['reservations'],'지연 징집 인구 예약 누락')

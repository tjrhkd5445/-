"""전쟁별 전투 경험 누적과 종전 후 군종별 고정 전훈평가. 재판정·추첨 없음."""
from 사건역량 import refresh

BRANCHES={'육군 지상작전 역량':'육군','해군·상륙작전 역량':'해군','항공작전·운항 역량':'공군'}

def active(state):return state['rules'].get('war_lessons',{}).get('enabled',False)

def register(project):
    return project.setdefault('war_lessons',{'battles':[],'scores':{k:0 for k in BRANCHES},'evaluated':False})

def accumulate(state,project,event,grade,target,turn):
    if not active(state):return None
    data=register(project)
    if data['evaluated']:raise ValueError('전훈평가 완료 전쟁에 전투 추가 금지')
    if any(b['event_id']==event['id'] for b in data['battles']):return None
    delta=1 if grade=='초성공' else -1 if grade=='초실패' else 0
    if target not in BRANCHES:
        if delta:raise ValueError('초등급 전투의 사전 지정 군종 역량 확인 필요')
        target=None
    row={'event_id':event['id'],'turn':turn,'front_id':event.get('front_id'),'title':event.get('title',event['id']),
         'grade':grade,'capacity':target,'delta':delta}
    data['battles'].append(row)
    if target:data['scores'][target]+=delta
    return row

def from_judgment(state,event,judgment):
    if not active(state) or event.get('event_kind')!='war':return None
    project_id=event.get('war_project_id') or event['choices'][judgment['choice']-1]['effect_plan']['war_project_id']
    project=next(p for p in state['projects'] if p['id']==project_id)
    target=event.get('capacity_contract',{}).get('choices',[{}]*len(event['choices']))[judgment['choice']-1].get('record_capacity')
    return accumulate(state,project,event,judgment['grade'],target,state['period']['turn'])

def schedule(state,project):
    if not active(state):return
    data=register(project)
    if data['evaluated']:return
    ident=project['id']+'-lessons'
    if not any(e['id']==ident for e in state['scheduled_events']):
        state['scheduled_events'].append({'id':ident,'turn':project['war_end_turn']+1,'field':'군','event_kind':'war_lessons',
            'title':project['enemy']+' 전쟁 전훈평가','war_project_id':project['id'],'fixed_evaluation':True})

def evaluate(state,project):
    """군종당 최대 한 구성. 전선/승패 무관 공유 전쟁 전체를 한 번만 평가."""
    if project['status']=='진행 중':raise ValueError('종전 이전 전훈 구성 지급 금지')
    data=register(project)
    if data['evaluated']:return None
    registry={b['keyword']:b for b in state['capacity_registry']}
    rows=[];changes=[]
    for target,branch in BRANCHES.items():
        battles=[b for b in data['battles'] if b['capacity']==target]
        total=sum(b['delta'] for b in battles)
        if total!=data['scores'][target]:raise ValueError('전훈 합계와 전투 이력 불일치')
        polarity=1 if total>=2 else -1 if total<=-2 else 0
        row={'capacity':target,'score':total,'positive_battles':sum(b['delta']==1 for b in battles),
             'negative_battles':sum(b['delta']==-1 for b in battles),'polarity':polarity,'component':None}
        if polarity:
            relevant=[b for b in battles if b['delta']==polarity]
            locations=list(dict.fromkeys(b['title'].split(' — ')[-1] for b in relevant))
            subject='·'.join(locations[:2])
            name=f"{project['enemy']} 전쟁 {branch} — {subject} {'작전 경험' if polarity>0 else '운용상 결함'}"
            item=registry[target];field='components' if polarity>0 else 'negative_components'
            if name in item[field]:raise ValueError('전훈 구성 이름 중복: 기존 출처 확인 필요')
            before=item['bonus'];count=len(item[field]);item[field].append(name);refresh(item)
            source={'event_id':project['id']+'-lessons','war_project_id':project['id'],'capacity':target,'component':name,
                    'polarity':polarity,'before':before,'after':item['bonus'],'score':total,'battle_ids':[b['event_id'] for b in relevant]}
            state.setdefault('capacity_component_history',[]).append(source)
            item.setdefault('component_sources',{})[name]=source.copy()
            changes.append({'target':target+(' 긍정 구성' if polarity>0 else ' 부정 구성'),'before':count,'after':count+1})
            row['component']=name;row['bonus_before']=before;row['bonus_after']=item['bonus']
        rows.append(row)
    data.update(evaluated=True,evaluated_turn=state['period']['turn'],evaluation=rows)
    reporter=next(p['name'] for p in state['portraits'] if p.get('office')=='군부대신')
    return {'id':project['id']+'-lessons','kind':'war_lessons','reporter':reporter,'title':project['enemy']+' 전쟁 전훈평가',
        'speech':'폐하, 각 군의 전투 기록을 대조하여 축적된 작전 경험과 운용상 결함을 정리했습니다.',
        'evaluation':rows,'changes':changes}

def process_due(state):
    if not active(state):return []
    due=[e for e in state['scheduled_events'] if e.get('event_kind')=='war_lessons' and e['turn']<=state['period']['turn']]
    rows=[]
    for event in due:
        project=next(p for p in state['projects'] if p['id']==event['war_project_id'])
        report=evaluate(state,project)
        if report:rows.append(report)
    consumed={e['id'] for e in due}
    state['scheduled_events']=[e for e in state['scheduled_events'] if e['id'] not in consumed]
    return rows

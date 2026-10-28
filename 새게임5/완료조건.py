"""사전 공개한 확인 항목과 사람의 근거 확인을 보존한다. 파일 열람·조건 자동 인정 없음."""
import copy

VERSION=1
STATES=('met','unmet','unverified')


def validate(spec,e):
    if 'completion_checklist' not in spec:return
    checklist=spec['completion_checklist']
    e.require(isinstance(checklist,dict) and type(checklist.get('version')) is int and checklist['version']==VERSION,'완료 확인표 버전 오류')
    items=checklist.get('items')
    e.require(isinstance(items,list) and bool(items),'완료 확인 항목 필요')
    seen=set()
    for item in items:
        e.require(isinstance(item,dict) and set(item)=={'id','condition','evidence_expected'},'확인 항목은 id/condition/evidence_expected만 지정')
        e.require(all(e.text(item[k]) for k in item),'확인 항목·필요 근거 작성 필요')
        e.require(item['id'] not in seen,'완료 확인 항목ID 중복');seen.add(item['id'])


def initialize(project,e):
    spec=project['choice']['project_spec'];validate(spec,e)
    if 'completion_checklist' not in spec:return
    project['completion_checklist']=copy.deepcopy(spec['completion_checklist'])
    project['completion_checklist_hash']=e.digest(project['completion_checklist'])
    project['completion_observations']={x['id']:{'status':'unverified','evidence_refs':[],'reason':None} for x in project['completion_checklist']['items']}
    project['completion_check_history']=[]


def checked(project,e):
    spec=project['choice']['project_spec']
    if 'completion_checklist' not in spec:
        e.require('completion_checklist' not in project,'기존 확인표 삭제 금지')
        return None
    validate(spec,e)
    checklist=project.get('completion_checklist')
    e.require(checklist==spec['completion_checklist'] and e.digest(checklist)==project.get('completion_checklist_hash'),'공개 완료 확인 항목 변경/스냅샷 누락')
    observations=project.get('completion_observations',{})
    e.require(set(observations)=={x['id'] for x in checklist['items']},'완료 확인 상태 누락/추가 금지')
    for row in observations.values():
        e.require(isinstance(row,dict) and row.get('status') in STATES,'완료 확인 상태 오류')
        refs=row.get('evidence_refs')
        e.require(isinstance(refs,list) and all(e.text(r) for r in refs),'근거 위치 목록 필요')
        if row['status']!='unverified':e.require(bool(refs) and e.text(row.get('reason')),'충족/미충족은 근거 위치와 판단 사유 필요')
    return observations


def gate(project,condition_met,e):
    observations=checked(project,e)
    if observations is None:return
    pending=[ident for ident,row in observations.items() if row['status']=='unverified']
    e.require(not pending,'완료 확인 미확인·판정 보류: '+', '.join(pending))
    e.require(condition_met==all(row['status']=='met' for row in observations.values()),'완료조건 충족 여부와 확인 기록 불일치')


def record(state,payload,e):
    e.require(isinstance(payload,dict),'완료 확인 입력 객체 필요')
    e.require(type(payload.get('expected_revision')) is int and payload['expected_revision']==state['revision'],'완료 확인 revision 불일치')
    def action(s):
        p=s['projects'].get(payload.get('project_id'))
        e.require(s['phase']=='open' and p is not None and p['status'] in ('active','awaiting_start'),'진행 중 사업 필요')
        observations=checked(p,e);e.require(observations is not None,'기존 사업에 확인 항목 소급 추가 금지·기존 완료 절차 사용')
        rows=payload.get('items');e.require(isinstance(rows,list) and bool(rows),'완료 확인 기록 필요')
        seen=set()
        for row in rows:
            e.require(isinstance(row,dict) and set(row)=={'id','status','evidence_refs','reason'},'확인 기록은 id/status/evidence_refs/reason만 지정')
            ident=row['id'];e.require(isinstance(ident,str) and ident in observations and ident not in seen,'미등록/중복 확인 항목');seen.add(ident)
            e.require(row['status'] in STATES and e.text(row['reason']),'상태와 판단 사유 필요')
            before=copy.deepcopy(observations[ident]);after={k:copy.deepcopy(row[k]) for k in ('status','evidence_refs','reason')}
            observations[ident]=after
            p['completion_check_history'].append({'id':ident,'quarter':s['quarter_index'],'revision':s['revision']+1,'before':before,'after':copy.deepcopy(after)})
        checked(p,e)
    return e.atomic(state,'record-project-conditions:'+str(payload.get('project_id')),action)


def view(state,ident,e):
    p=state['projects'].get(ident);e.require(p is not None,'진행사업ID 필요')
    observations=checked(p,e)
    return {'project_id':ident,'title':p['title'],'status':p['status'],'due':p['due'],'expected_revision':state['revision'],
        'completion_condition':p['choice']['project_spec']['completion_condition'],'structured':observations is not None,
        'items':[] if observations is None else [dict(copy.deepcopy(item),**copy.deepcopy(observations[item['id']])) for item in p['completion_checklist']['items']],
        'ready':observations is not None and all(row['status']!='unverified' for row in observations.values()),'state_changed':False}

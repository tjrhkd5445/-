"""대사·6등급 성과표 작성 전 읽기 전용 설계 검수. 최종 공개 검수는 유지한다."""
import copy
from decimal import Decimal, InvalidOperation


def check(state, payload, e):
    event=copy.deepcopy(payload.get('payload',payload))
    snapshot=copy.deepcopy(state)
    errors=[]

    def run(path, fn):
        try:fn()
        except (ValueError, KeyError, TypeError, IndexError, InvalidOperation, OverflowError) as exc:
            errors.append({'path':path,'message':str(exc)})

    def need(ok,message):
        if not ok:raise ValueError(message)

    def text(value):return isinstance(value,str) and bool(value.strip())
    def number(value):
        need(not isinstance(value,bool),'숫자에 bool 사용 금지')
        value=Decimal(str(value));need(value.is_finite() and value>=0,'유한한 0 이상 수치 필요');return value

    slot=next((x for x in snapshot['schedule'] if x['id']==event.get('slot_id')),None)
    if slot is None:return {'valid':False,'stage':'design','state_changed':False,'errors':[{'path':'slot_id','message':'현재 편성 슬롯 필요'}]}
    need_choices=event.get('choices')
    if not isinstance(need_choices,list) or not need_choices:
        return {'valid':False,'stage':'design','state_changed':False,'errors':[{'path':'choices','message':'행동 설계 선택지 목록 필요'}]}
    if payload.get('draft_version') is not None:
        run('draft_version',lambda:need(payload.get('draft_version')==e.dependency('사건입력틀').VERSION and payload.get('command')=='publish','대응안 publish 입력틀 필요·상황/정치 자유행동 최초 공개는 기존 경로 사용'))
    def population():
        nonlocal event
        event=e.dependency('인구정착보상').prepare(snapshot,event,slot,e)
    run('population_settlement',population)
    # Hydrate reuses the production checks for frozen facts, core target and response allocation.
    def frozen():
        nonlocal event
        if slot.get('generation_version') in (1,2):event=e.dependency('사건생성절차').hydrate(event,slot,e)
        else:
            need(not any(x['slot_id']==slot['id'] for x in snapshot['events'].values() if x['quarter']==snapshot['quarter_index']),'이미 공개한 사건은 설계 변경 금지')
        need(not any(x['slot_id']==slot['id'] for x in snapshot['events'].values() if x['quarter']==snapshot['quarter_index']),'이미 공개한 사건은 설계 변경 금지')
    run('frozen_context',frozen)
    # Retain partial facts for independent diagnostics if hydration failed.
    for key,source in [('type','drawn_type'),('field_ids','field_ids'),('reporter_id','reporter_id')]:
        event.setdefault(key,slot.get(source))
    run('people_fields',lambda:e.dependency('인물분야').validate_event(snapshot,event,slot))
    run('type_reason',lambda:need(text(event.get('type_reason')),'유형 판단 근거 필요'))
    if event.get('type')=='actual_opposition':
        def opponent():
            item=event.get('opponent',{});need(all(text(item.get(k)) for k in ('name','action','failure_effect')),'상대·실제 행동·실패 효과 필요')
            actors=slot.get('situation',{}).get('stakeholders',event.get('stakeholder_review',[]))
            need(any(a['actor']==item['name'] and a['action']==item['action'] for a in actors),'고정 이해관계자의 상대·행동과 일치해야 함')
        run('opponent',opponent)
    run('numbers',lambda:need([c.get('number') for c in event['choices']]==list(range(1,len(event['choices'])+1)),'선택지 연속번호 필요'))
    for index,c in enumerate(event['choices']):
        path=f'choices[{index}]'
        def response(c=c):
            r=c.get('response',{});need(all(text(r.get(k)) for k in ('action','burden','observable_result')),'조치·부담·확인할 결과 필요')
        run(path+'.response',response)
        run(path+'.basis',lambda c=c:e.basis(snapshot,c['basis'],event['field_ids'],person_id=c['proposer_id'],experience_field_ids=[c['component_spec']['field_id']]))
        def cost(c=c):
            need(c.get('mode') in ('immediate','project'),'즉시형/장기형 필요')
            cash=number(c.get('cash_cost'));need(c.get('reward_kind') in ('무료즉시','유료즉시'),'무료/유료 구분 필요')
            need(c['reward_kind']!='무료즉시' or cash==0,'무료안 비용은 0이어야 함')
            if c['mode']=='project':
                spec=c['project_spec'];need(spec.get('project_type') in e.PROJECT_TYPES,'장기 구축형/목표형 필요')
                for key in ('cash','duration'):
                    values=spec[key];need(set(values)=={'min','base','max'},'장기 비용·기간 최소/기본/최대 필요')
                    lo,base,hi=[number(values[k]) for k in ('min','base','max')];need(lo<=base<=hi,'장기 비용·기간 범위 오류')
                    if key=='duration':need(lo>=1 and all(number(v)==int(number(v)) for v in values.values()),'기간은 양의 정수')
                need(cash==number(spec['cash']['base']),'장기 기본비와 선택지 비용 불일치')
            e.dependency('사건생성절차').validate_deficit_choice(snapshot,c,slot,e)
        run(path+'.cost_project',cost)
        def growth(c=c):
            c.setdefault('growth_targets',[])
            if c['growth_targets']:
                e.dependency('성장보상배분').prepare(c,snapshot,slot)
                e.dependency('성장보상배분').validate(snapshot,c,publication=True)
                checked=e.LINKS.validate_growth_targets(event['field_ids'],c['growth_targets'],aviation_introduced=snapshot['aviation_introduced'])
                for target in checked:e.target(snapshot,target)
        run(path+'.growth_targets',growth)
        def effect(c=c):
            r=c.get('effect_review',{});need(all(text(r.get(k)) for k in ('direct_result','reason','nonduplication')),'직접 성과·효과 근거·중복 검토 필요')
            secondary=r.get('secondary',[]);need(isinstance(secondary,list),'보조 효과 목록 필요')
            kinds={r.get('primary'),*secondary};need(len(secondary)==len(set(secondary)) and r.get('primary') not in secondary,'효과 중복 금지')
            need(kinds<=e.dependency('효과선정').COMMON or kinds=={'dedicated'},'지원되지 않는 효과 선정')
            spec=c.get('project_spec',{});targets=c.get('growth_targets',[])
            if 'facility' in kinds:
                need(c.get('mode')=='project' and spec.get('project_type')=='construction','시설은 장기 구축형 필요')
                need(len(targets)==1,'시설은 직접 성장 대상 하나 필요')
                item=spec.get('facility_capacity',{})
                need(item.get('kind')=='facility' and item.get('country')=='조선' and item.get('field_id') in e.LINKS.ALL_FIELDS and type(item.get('modifier')) is int and item['modifier']>0,'시설 역량 귀속·양수 보정 필요')
                need(item.get('field_name')==e.LINKS.ALL_FIELDS[item['field_id']]['name'] and text(item.get('name')),'시설 이름·역량 분야명 필요')
                need(all(text(spec.get(k)) for k in ('facility_location','facility_scale','facility_technology','facility_operation')),'시설 입지·규모·기술·운영 조건 필요')
                need('public_facility' not in spec and not kinds&{'cash','finance_rule'},'시설 수익 중복 금지')
            if 'negative_removal' in kinds:
                need(slot.get('kind')=='special','부정치 해소는 지정 특별사건만')
                need(c.get('mode')=='project' and spec.get('project_type')=='objective','부정치 해소는 장기 목표형 필요')
                need(len(targets)==1 and text(r.get('target')),'해소 대상과 완료 성장 한 분야 필요')
            if 'diplomatic_attitude' in kinds:
                need(text(r.get('country')) and text(r.get('contact_basis')),'상대국·실제 접촉 경로 필요');need(not targets,'태도 개선에 국정 성장 중복 금지')
            if 'cash' in kinds:need(text(r.get('cash_source')) and r.get('cash_not_already_counted') is True,'현금 재원·기존 정산 미포함 확인 필요')
            if 'political_influence' in kinds:need(not event.get('opponent',{}).get('country') and event['type'] in ('policy_competition','actual_opposition'),'정치 영향력은 국내 대항만 지원')
            if 'military_asset' in kinds:need(kinds=={'military_asset'} and bool(spec.get('military_asset') or c.get('army_action')),'군사 자산 독립 효과·명세 필요')
            if 'military_service_reform' in kinds:need(kinds=={'military_service_reform'} and bool(spec.get('service_reform')),'군역 시범 독립 효과·명세 필요')
            if kinds=={'dedicated'}:need(text(r.get('dedicated_basis')),'전용 효과의 기존 지원 경로 근거 필요')
            if kinds=={'growth'}:need(bool(targets),'성장 대상 필요')
            if targets:need(bool(kinds&{'growth','facility','negative_removal'}),'선정 효과에 없는 성장 보상 혼입')
        run(path+'.effect_review',effect)
        if c.get('requirement') is not None:run(path+'.requirement',lambda c=c:e.dependency('통합판정').level(c['requirement']))
    return {'valid':not errors,'stage':'design','state_changed':False,'errors':errors,
            'checked':'고정 추첨·상황/인물·분야/행동/효과 설계/대상/비용·사업 유형',
            'not_checked':['대사·제목','등급별 수치와 실제 효과표 일치','전용 경로의 전체 명세·완료 조건','최종 공개·판정 검수'],
            'next':'오류 경로만 수정한다. 통과하면 대사·성과표를 작성하고 check-event-draft/publish의 최종 검수를 수행한다.'}

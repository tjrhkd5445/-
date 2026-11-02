"""43개 인물 전담 분야와 명시 단일 귀속 이관. 과거 공개안·완료 보정은 보존한다."""
import copy
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parent
RULE=json.loads((ROOT/'인물분야규칙.json').read_text())
RULE['fields']=json.loads((ROOT/RULE['person_catalog']).read_text())['fields']
FIELDS={x['id']:x for x in RULE['fields']}
BY_PERSON={x['person_id']:x for x in RULE['fields']}


def require(ok,message):
    if not ok:raise ValueError(message)


def signature():return hashlib.sha256(json.dumps(RULE,ensure_ascii=False,sort_keys=True).encode()).hexdigest()


def active(state):return state.get('person_field_version')==2


def old_target(fid):return RULE['legacy_field_targets'][str(fid)]


def capacity(state,country,fid):
    rows=state['field_capacities'][country]
    row=rows[str(fid)] if str(fid) in rows else state['legacy_field_capacities'][country][str(fid)]
    if fid==101 and row['name']!=FIELDS[101]['name']:
        row=copy.deepcopy(row);row['name']=FIELDS[101]['name']
    return row


def available(state,field,kind):
    if kind not in field['slots']:return False
    if field.get('requires_aviation') and not state['aviation_introduced']:return False
    person=state['people'][field['person_id']]
    if field.get('requires_aviation'):return bool(person.get('office')) and state['aviation_introduced']
    if field.get('country'):
        country=field['country'];profile=state.get('diplomacy_registry',{}).get('countries',{}).get(country)
        if profile is None:
            profile=json.loads((ROOT/'외교설정.json').read_text())['countries'][country]
        return country in state['attitudes'] and profile['appeared'] is True and profile['contact'] is True
    return person.get('active_at_start') is True


def pool(state,kind):return [fid for fid,f in FIELDS.items() if available(state,f,kind)]


def foreign_country(person_id):return BY_PERSON.get(person_id,{}).get('country')


def proposer_faction(state,person_id):
    country=foreign_country(person_id)
    if country:
        settings=json.loads((ROOT/'외교설정.json').read_text())['countries'][country]
        return state.get('diplomacy_registry',{}).get('countries',{}).get(country,settings)['supporting_faction']
    return state['people'][person_id]['faction']


def migration_plan(state):
    require(not active(state),'인물별43분야 이미 이관됨')
    require(len(FIELDS)==43 and len(BY_PERSON)==43 and set(BY_PERSON)==set(state['people']),'43명·43분야 대응 불일치')
    plan=[]
    for item in state['modifiers']:
        fid=RULE['modifier_targets'].get(item['id'])
        require(fid in FIELDS,'새 보정의 단일 귀속 이관표 필요: '+item['id'])
        plan.append({'modifier_id':item['id'],'old_field_id':item['field_id'],'new_field_id':fid,'modifier':item['modifier']})
    return plan


def activate(state,payload,e):
    def action(s):
        require(isinstance(payload.get('player_text'),str) and payload['player_text'].strip(),'43분야 이관 사용자 원문 필요')
        plan=migration_plan(s);lookup={x['modifier_id']:x for x in plan}
        s['legacy_field_capacities']=copy.deepcopy(s['field_capacities'])
        before={m['id']:m['modifier'] for m in s['modifiers']}
        for item in s['modifiers']:
            target=FIELDS[lookup[item['id']]['new_field_id']]
            item['legacy_field_id']=item['field_id'];item['field_id']=target['id'];item['field_name']=target['name'];item['scope']=target['name']+' 분야 전체'
        for reservation in s.get('facility_modifier_reservations',[]):
            item=reservation['modifier'];fid=lookup.get(item['id'],{}).get('new_field_id')
            if fid is None:
                require(reservation.get('status')!='pending','예약 시설의 개별 이관표 필요: '+item['id'])
                continue
            item['field_id']=fid;item['field_name']=FIELDS[fid]['name'];item['scope']=FIELDS[fid]['name']+' 분야 전체'
        require(before=={m['id']:m['modifier'] for m in s['modifiers']},'이관 중 보정ID·값·개수 변경 금지')
        s['person_field_version']=2
        s['person_field_migration']={'quarter':s['quarter_index'],'catalog_hash':signature(),'rows':plan,'player_text':payload['player_text']}
    return e.atomic(state,'activate-person-fields',action)


def validate_event(state,event,slot):
    if not active(state):
        require(not any(fid in FIELDS for fid in event['field_ids']),'43분야 명시 이관 전 신규 분야 사용 금지')
        return
    new=any(fid in FIELDS for fid in event['field_ids'])
    if not new:
        require(all(not foreign_country(c['proposer_id']) for c in event['choices']),'외국 대표안은 국가별 신규 전담 분야 필요')
        return
    require(all(fid in FIELDS for fid in event['field_ids']),'구형·신규 분야 혼합 금지')
    if slot.get('choice_opportunity_version')==2 and slot.get('choice_factions'):
        require(event['type']=='actual_opposition' and not event.get('opponent',{}).get('country'),'정치 영향력은 국내 실제대항 전용')
        require(event['opponent'].get('faction')==slot['opponent_faction'],'추첨 상대 파벌 변경 금지')
        for c, faction in zip(event['choices'],slot['choice_factions']):
            require(not foreign_country(c['proposer_id']) and proposer_faction(state,c['proposer_id'])==faction and faction!=slot['opponent_faction'],'정치 효과 배정 파벌 변경/동일 파벌 금지')
    kind=slot.get('kind','central')
    if kind=='special':
        central_pilot=any(slot.get('node_id') in c.get('project_spec',{}).get('service_reform',{}).get('node_ids',[]) for c in event['choices'])
        kind='central' if slot.get('node_id') is None or central_pilot else 'regional'
    def publication_available(fid):
        field=FIELDS[fid]
        if available(state,field,kind):return True
        # 최초 수교 특별사건은 태도 점수를 만들지 않고 접촉한 국가의 분야를 보존한다.
        country=field.get('country')
        profile=state.get('diplomacy_registry',{}).get('countries',{}).get(country,{})
        initial=any(c.get('cooperation_spec',{}).get('initial_relation') is True and c['cooperation_spec'].get('country')==country and c.get('mode')=='project' and c.get('project_spec',{}).get('project_type')=='objective' for c in event['choices'])
        return slot.get('kind')=='special' and kind in field['slots'] and bool(country) and initial and profile.get('appeared') is True and profile.get('contact') is True
    # 자유행동의 미사용 논의 분야는 실제 제안자나 자동 가산 역량이 아니다.
    checked_fields=event['field_ids']
    if event.get('free_action') is True:
        checked_fields={event['field_ids'][0],*(c['component_spec']['field_id'] for c in event['choices'])}
    require(all(publication_available(fid) for fid in checked_fields),'중앙/지역 범위·활성 인물·외교 접촉 조건 불충족')
    require(event['reporter_id']==FIELDS[event['field_ids'][0]]['person_id'],'최초 분야 전담자가 보고자·1번 제안자')
    for choice in event['choices']:
        fid=choice['component_spec']['field_id']
        if event.get('free_action') is True and choice['number']==1:
            representative=BY_PERSON.get(choice['proposer_id'])
            require(representative is not None and publication_available(representative['id']),'자유행동 대표 집행자의 범위·활성 인물·외교 접촉 조건 불충족')
            require(fid in event['field_ids'],'자유행동 출처 역량은 사건 분야에서 선정')
            continue
        require(fid in event['field_ids'] and choice['proposer_id']==FIELDS[fid]['person_id'],'제안자와 전담 사건분야·판정 역량 불일치')


def validate(state):
    if not active(state):return
    require(len(state['field_capacities']['조선'])==43 and set(map(int,state['field_capacities']['조선']))==set(FIELDS),'현재43개 역량 집계 불일치')
    require(all(m['field_id'] in FIELDS for m in state['modifiers']),'이관 후 구형 역량 구성 잔존')
    require(len({r['modifier_id'] for r in state['person_field_migration']['rows']})==len(state['person_field_migration']['rows']),'보정별 이관 중복')

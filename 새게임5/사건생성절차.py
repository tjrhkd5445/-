"""신규 일반 사건의 단계별 추첨. 창작/재추첨/판정은 하지 않는다."""
import copy
import random
import json
from pathlib import Path

VERSION=2
OPPORTUNITY=json.loads(Path(__file__).with_name('핵심효과추첨.json').read_text())
GENERAL=tuple(range(1,26))
CENTRAL=tuple(range(26,33))


def initial_slot(seed, quarter, slot_id, kind, aviation):
    return {'numbered_policy_version':1,'generation_version':VERSION,'generation_stage':'awaiting_opportunity','field_ids':[]}


def draw_opportunity(state, payload, e):
    def action(s):
        slot=slot_for(s,payload['slot_id'],e)
        e.require(slot['generation_version']==2 and slot['generation_stage']=='awaiting_opportunity','핵심효과 검토 후 최초1회 추첨')
        reviews=payload['reviews'];weights=OPPORTUNITY['weights']
        e.require(set(reviews)==set(weights),'6계열 실행가능성 검토 필요')
        eligible={}
        for kind in weights:
            review=reviews[kind]
            e.require(type(review.get('eligible')) is bool and bool(review.get('reason','').strip()),'계열별 가능 여부·근거 필요')
            if not review['eligible']:continue
            if kind!='growth':
                e.require(bool(review.get('target','').strip()),'실행 가능한 구체 대상 필요')
                fields=review.get('field_ids',[])
                e.require(bool(fields) and len(fields)==len(set(fields)) and set(fields)<=set(e.dependency('인물분야').FIELDS if slot.get('person_field_version')==2 else OPPORTUNITY['effect_links'][kind]),'대상에 연결되는 최초 분야 후보 필요')
                if kind=='diplomatic_attitude':
                    e.require(review['target'] in s['attitudes'] and bool(review.get('contact_basis','').strip()),'등록 상대국·실제 접촉 경로 필요')
            eligible[kind]=weights[kind]
        e.require('growth' in eligible,'일반 국정 성장 후보 유지 필요')
        rng=random.Random(f'{s["seed"]}:opportunity-v2:{s["quarter_index"]}:{slot["id"]}')
        kinds=list(eligible);draw=rng.randrange(sum(eligible.values()))
        for kind in kinds:
            draw-=eligible[kind]
            if draw<0:break
        if kind=='growth':
            scores=OPPORTUNITY['local_scores'] if slot['kind']=='regional' else [x for x in OPPORTUNITY['central_scores'] if x!='공군' or s['aviation_introduced']]
            target=rng.choice(scores);fields=OPPORTUNITY['growth_links'][target]
        else:target=reviews[kind]['target'];fields=reviews[kind]['field_ids']
        if slot.get('person_field_version')==2:
            registry=e.dependency('인물분야');allowed=registry.pool(s,slot['kind'])
            if kind=='growth':
                fields=[fid for fid in allowed if target in {score for values in registry.FIELDS[fid]['growth_recommendations'].values() for score in values}]
            else:
                e.require(set(fields)<=set(registry.FIELDS),'새 인물분야 ID로 핵심 효과 연결 필요')
                fields=[fid for fid in fields if fid in allowed and kind in registry.FIELDS[fid]['effect_types']]
            e.require(bool(fields),'해당 효과·중앙/지역 범위에 활성 전담 인물 없음')
        field=rng.choice(fields)
        slot.update(opportunity_review=copy.deepcopy(reviews),opportunity_weights=eligible,core_effect=kind,core_target=target,
                    primary_field_id=field,field_ids=[field],drawn_type='policy_competition' if slot.get('numbered_policy_version') else ('policy_competition','actual_opposition')[rng.randrange(2)],generation_stage='awaiting_situation')
        if slot.get('person_field_version')==2:slot['reporter_id']=e.dependency('인물분야').FIELDS[field]['person_id']
        e.dependency('외교사건').prepare_slot(s,slot)
    return e.atomic(state,'draw-core-opportunity:'+payload['slot_id'],action)


def slot_for(state, slot_id, e):
    e.require(state['phase']=='open','분기 열림 필요')
    slot=next((r for r in state['schedule'] if r['id']==slot_id),None)
    e.require(slot is not None and slot.get('generation_version') in (1,2),'신규 일반 슬롯 필요')
    e.require(not any(v['slot_id']==slot_id and v['quarter']==state['quarter_index'] for v in state['events'].values()),'공개 사건 변경 금지')
    return slot


def freeze(state, payload, e):
    def action(s):
        slot=slot_for(s,payload['slot_id'],e)
        e.require(slot['generation_stage']=='awaiting_situation','상황 재고정/임의 재작성 금지')
        prepared=e.dependency('사건유형검수').prepare_situation(payload['situation'])
        # problem 원문이 공개 보고 대사다. 나머지는 짧은 내부 근거다.
        e.dependency('대사검수').validate_text(prepared['situation']['problem'])
        reporter=slot.get('reporter_id') if slot.get('person_field_version')==2 else payload['reporter_id']
        e.require('reporter_id' not in payload or payload['reporter_id']==reporter,'최초 분야 전담 보고자 변경 금지')
        e.person(s,reporter)
        slot.update(prepared,reporter_id=reporter,generation_stage='situation_fixed')
    return e.atomic(state,'freeze-situation:'+payload['slot_id'],action)


def draw_responses(state, payload, e):
    def action(s):
        slot=slot_for(s,payload['slot_id'],e)
        e.require(slot['generation_stage']=='situation_fixed','상황 고정 후 추가분야 최초1회만 추출')
        rng=random.Random(f'{s["seed"]}:responses-v1:{s["quarter_index"]}:{slot["id"]}')
        pool=GENERAL if slot['generation_version']==2 else tuple(list(range(1,18))+list(range(22,26)))
        if slot.get('person_field_version')==2:pool=e.dependency('인물분야').pool(s,slot['kind'])
        slot['field_ids']=[slot['primary_field_id']]+rng.sample([i for i in pool if i!=slot['primary_field_id']],2)
        slot['generation_stage']='awaiting_responses'
    return e.atomic(state,'draw-response-fields:'+payload['slot_id'],action)


def block(state, payload, e):
    def action(s):
        slot=slot_for(s,payload['slot_id'],e)
        e.require(slot['generation_stage']=='awaiting_responses','대응안 작성 단계에서만 보류 가능')
        e.require(all(isinstance(payload.get(k),str) and payload[k].strip() for k in ('reason','alternatives')),'연결 불가 이유와 플레이어 처리 대안 필요')
        slot.update(generation_stage='awaiting_player_decision',generation_block={k:payload[k] for k in ('reason','alternatives')})
    return e.atomic(state,'block-generation:'+payload['slot_id'],action)


def hydrate(event, slot, e):
    """고정 원문을 재사용하고 호출자가 다른 사본을 보내면 거부한다."""
    e.require(slot['generation_stage']=='awaiting_responses','상황/추가분야 준비 또는 플레이어 결정 필요')
    fields={'type':slot['drawn_type'],'field_ids':slot['field_ids'],'reporter_id':slot['reporter_id'],
            'situation':slot['situation'],'situation_hash':slot['situation_hash'],
            'speech':slot['situation']['problem'],'stakeholder_review':slot['situation']['stakeholders']}
    out=copy.deepcopy(event)
    for key,value in fields.items():
        e.require(key not in out or out[key]==value,'고정 생성 입력 변경 금지: '+key)
        out[key]=copy.deepcopy(value)
    e.require(len(out.get('choices',[]))==3,'신규 일반 사건은 추출분야별3안 필요')
    e.require([c['component_spec']['field_id'] for c in out['choices']]==slot['field_ids'],'최초/추가분야 순서대로 대응안 작성 필요')
    if slot.get('generation_version')==2:
        first=out['choices'][0]
        e.require(first['effect_review']['primary']==slot['core_effect'],'1번은 추첨된 핵심 효과를 제공해야 함')
        if slot['core_effect']=='growth':
            e.require(any(t['score']==slot['core_target'] and (t.get('node_id')==slot['node_id'] if slot['kind']=='regional' else t['scope']=='central') for t in first.get('growth_targets',[])),'1번 핵심 국정 성장 기회 누락')
        if slot['core_effect']=='diplomatic_attitude':
            e.require(first['effect_review'].get('country')==slot['core_target'],'추첨된 상대국 변경 금지')
        if slot['core_effect'] not in ('growth','diplomatic_attitude'):
            e.require(first['effect_review'].get('target')==slot['core_target'],'추첨된 개선 대상 변경 금지')
        out.update(generation_version=2,core_effect=slot['core_effect'],core_target=slot['core_target'])
        if slot.get('person_field_version')==2:out.update(person_field_version=2,person_field_catalog_hash=e.dependency('인물분야').signature())
        e.require(all('negative_removal' not in {c['effect_review']['primary'],*c['effect_review'].get('secondary',[])} for c in out['choices']),'부정치 해소는 사용자 지정 특별사건만')
    if slot.get('diplomacy_selection'):
        e.require('diplomacy_selection' not in out or out['diplomacy_selection']==slot['diplomacy_selection'],'외교 후보·상대국 변경 금지')
        out['diplomacy_selection']=copy.deepcopy(slot['diplomacy_selection'])
    if out['type']=='actual_opposition':
        opponent=out['opponent']
        actors=slot['situation']['stakeholders']
        actor=next((a for a in actors if a['actor']==opponent['name']),None)
        e.require(actor is not None,'고정 상황의 상대 필요')
        e.require('action' not in opponent or opponent['action']==actor['action'],'고정 상대 행동 변경 금지')
        opponent['action']=actor['action']
    return out

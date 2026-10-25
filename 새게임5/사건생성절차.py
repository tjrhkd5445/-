"""신규 일반 사건의 단계별 추첨. 창작/재추첨/판정은 하지 않는다."""
import copy
import random
import json
from pathlib import Path

VERSION=1
RULE=json.loads((Path(__file__).parent/'시작설정.json').read_text())['event_generation']['field_selection']
GENERAL=tuple(RULE['regional_primary_ids'])
CENTRAL=tuple(RULE['central_primary_ids'])


def initial_slot(seed, quarter, slot_id, kind, aviation):
    pool=GENERAL if kind=='regional' else tuple(i for i in CENTRAL if aviation or i!=31)
    rng=random.Random(f'{seed}:generation-v1:{quarter}:{slot_id}')
    field=rng.choice(pool)
    event_type=('policy_competition','actual_opposition')[rng.randrange(2)]
    return {'generation_version':VERSION,'primary_field_id':field,'field_ids':[field],
            'drawn_type':event_type,'generation_stage':'awaiting_situation'}


def slot_for(state, slot_id, e):
    e.require(state['phase']=='open','분기 열림 필요')
    slot=next((r for r in state['schedule'] if r['id']==slot_id),None)
    e.require(slot is not None and slot.get('generation_version')==VERSION,'신규 일반 슬롯 필요')
    e.require(not any(v['slot_id']==slot_id and v['quarter']==state['quarter_index'] for v in state['events'].values()),'공개 사건 변경 금지')
    return slot


def freeze(state, payload, e):
    def action(s):
        slot=slot_for(s,payload['slot_id'],e)
        e.require(slot['generation_stage']=='awaiting_situation','상황 재고정/임의 재작성 금지')
        prepared=e.dependency('사건유형검수').prepare_situation(payload['situation'])
        # problem 원문이 공개 보고 대사다. 나머지는 짧은 내부 근거다.
        e.dependency('대사검수').validate_text(prepared['situation']['problem'])
        e.person(s,payload['reporter_id'])
        slot.update(prepared,reporter_id=payload['reporter_id'],generation_stage='situation_fixed')
    return e.atomic(state,'freeze-situation:'+payload['slot_id'],action)


def draw_responses(state, payload, e):
    def action(s):
        slot=slot_for(s,payload['slot_id'],e)
        e.require(slot['generation_stage']=='situation_fixed','상황 고정 후 추가분야 최초1회만 추출')
        rng=random.Random(f'{s["seed"]}:responses-v1:{s["quarter_index"]}:{slot["id"]}')
        slot['field_ids']=[slot['primary_field_id']]+rng.sample([i for i in GENERAL if i!=slot['primary_field_id']],2)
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
    if out['type']=='actual_opposition':
        opponent=out['opponent']
        actors=slot['situation']['stakeholders']
        actor=next((a for a in actors if a['actor']==opponent['name']),None)
        e.require(actor is not None,'고정 상황의 상대 필요')
        e.require('action' not in opponent or opponent['action']==actor['action'],'고정 상대 행동 변경 금지')
        opponent['action']=actor['action']
    return out

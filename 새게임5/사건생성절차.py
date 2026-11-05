"""신규 일반 사건의 단계별 추첨. 창작/재추첨/판정은 하지 않는다."""
import copy
import random
import json
from pathlib import Path

VERSION=2
OPPORTUNITY=json.loads(Path(__file__).with_name('핵심효과추첨.json').read_text())
GENERAL=tuple(range(1,26))
CENTRAL=tuple(range(26,33))


def growth_scores(state, kind):
    """사건 위치와 점수 저장 범위를 구분한다. 중앙도 거점 점수를 개선할 수 있다."""
    scores=list(OPPORTUNITY['local_scores'])
    if kind=='central':
        scores+=OPPORTUNITY['central_scores']
    return [score for score in scores if score!='왕권' and (score!='공군' or state['aviation_introduced'])]


def matches_growth_target(target, score, slot):
    if target.get('score')!=score:return False
    if score in OPPORTUNITY['local_scores']:
        return target.get('scope')=='node' and bool(target.get('node_id')) and (slot['kind']=='central' or target['node_id']==slot['node_id'])
    return target.get('scope')=='central' and target.get('node_id') is None


def initial_slot(seed, quarter, slot_id, kind, aviation):
    return {'drawn_type':('policy_competition','actual_opposition')[random.Random(f'{seed}:event-type-v2:{quarter}:{slot_id}').randrange(2)],'event_type_draw_version':1,'numbered_policy_version':1,'generation_version':VERSION,'generation_stage':'awaiting_opportunity','field_ids':[],'response_allocation_version':1,'political_event_version':1,'political_coordination_version':1,'concept_review_required':1,'field_linkage_version':1,'difficulty_review_version':1,'choice_opportunity_version':OPPORTUNITY['choice_selection']['version']}



def draw_choice(state, slot, number, reviews, used_fields, rng, e):
    """효과 가중 추첨 → 공통 분야 최소 배정 우선 → 연결 대상 추첨."""
    registry=e.dependency('인물분야')
    e.require(isinstance(reviews,dict) and set(reviews)==set(OPPORTUNITY['weights']),'선택지별 6계열 실행가능성 검토 필요')
    reviews=copy.deepcopy(reviews)
    if e.dependency('현금운영').blocked(state,e):
        reviews['facility']={'eligible':False,'reason':'현금 음수: 신규 일반 사건의 시설 확충 제외'}
    allowed=[fid for fid in registry.pool(state,slot['kind']) if fid not in used_fields]
    candidates={};weights={}
    for kind,weight in OPPORTUNITY['weights'].items():
        review=reviews[kind]
        e.require(type(review.get('eligible')) is bool and isinstance(review.get('reason'),str) and bool(review['reason'].strip()),'계열별 가능 여부·근거 필요')
        if not review['eligible']:continue
        supplied=review.get('field_ids')
        # 상황 고정 후 추가안은 성장도 실제 상황에 연결되는 후보를 명시한다.
        if kind!='growth' or number>1:
            e.require(isinstance(supplied,list) and bool(supplied),'효과·고정 상황에 연결되는 분야 후보 필요')
        if supplied is not None:
            e.require(isinstance(supplied,list) and all(type(fid) is int and fid in registry.FIELDS for fid in supplied) and len(set(supplied))==len(supplied),'연결 분야 후보 오류')
        if kind!='growth':
            e.require(isinstance(review.get('target'),str) and bool(review['target'].strip()),'실행 가능한 구체 대상 필요')
        if kind=='diplomatic_attitude':
            e.require(review['target'] in state['attitudes'] and bool(review.get('contact_basis','').strip()),'등록 상대국·실제 접촉 경로 필요')
        fields=[fid for fid in allowed if (supplied is None or fid in supplied) and kind in registry.FIELDS[fid]['effect_types']]
        targets={}
        if kind=='growth':
            scores=growth_scores(state,slot['kind'])
            for fid in fields:
                recommendations={score for values in registry.FIELDS[fid]['growth_recommendations'].values() for score in values}
                targets[fid]=[score for score in scores if score in recommendations]
            fields=[fid for fid in fields if targets[fid]]
        if fields:
            weights[kind]=weight;candidates[kind]=(fields,targets)
    e.require(bool(weights),'효과·상황에 맞는 서로 다른 전문 분야 부족·플레이어 결정 필요')
    draw=rng.randrange(sum(weights.values()))
    for kind,weight in weights.items():
        draw-=weight
        if draw<0:break
    fields,targets=candidates[kind]
    # 지역·중앙과 선택지 번호를 구분하지 않는 공통 분야 통계. 과거 기록은 소급 집계하지 않는다.
    counts=state.setdefault('choice_field_allocations',{})
    lowest=min(counts.get(str(fid),0) for fid in fields)
    least=[fid for fid in fields if counts.get(str(fid),0)==lowest]
    fid=rng.choice(least)
    target=rng.choice(targets[fid]) if kind=='growth' else reviews[kind]['target']
    row={'number':number,'effect':kind,'target':target,'field_id':fid,'reviews':reviews,
         'weights':weights,'eligible_fields':fields,'least_used_fields':least,'count_before':lowest}
    counts[str(fid)]=lowest+1
    effect_counts=state.setdefault('choice_effect_allocations',{})
    effect_counts[kind]=effect_counts.get(kind,0)+1
    return row


def draw_primary(state, slot, payload, e):
    rng=random.Random(f'{state["seed"]}:choice-opportunity-v1:{state["quarter_index"]}:{slot["id"]}:1')
    row=draw_choice(state,slot,1,payload['reviews'],[],rng,e)
    slot.update(opportunity_review=copy.deepcopy(row['reviews']),opportunity_weights=row['weights'],
                core_effect=row['effect'],core_target=row['target'],primary_field_id=row['field_id'],
                field_ids=[row['field_id']],choice_opportunities=[row],
                drawn_type=('policy_competition','actual_opposition')[rng.randrange(2)],generation_stage='awaiting_situation')
    slot['reporter_id']=e.dependency('인물분야').FIELDS[row['field_id']]['person_id']
    e.dependency('정치사건').draw(state,slot)
    e.dependency('외교사건').prepare_slot(state,slot)


def draw_opportunity(state, payload, e):
    def action(s):
        slot=slot_for(s,payload['slot_id'],e)
        e.require(slot['generation_version']==2 and slot['generation_stage']=='awaiting_opportunity','핵심효과 검토 후 최초1회 추첨')
        if slot.get('choice_opportunity_version')==2 and slot.get('person_field_version')==2:
            e.dependency('공통사건생성').draw(s,slot,payload,e)
            return
        if slot.get('choice_opportunity_version')==1 and slot.get('person_field_version')==2:
            draw_primary(s,slot,payload,e)
            return
        reviews=copy.deepcopy(payload['reviews']);weights=OPPORTUNITY['weights']
        if e.dependency('현금운영').blocked(s,e):
            reviews['facility']={'eligible':False,'reason':'현금 음수: 신규 일반 사건은 무료안만 허용하며 시설 확충은 재원 확보 후 제시'}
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
            scores=growth_scores(s,slot['kind'])
            if slot.get('person_field_version')==2:
                registry=e.dependency('인물분야');allowed=registry.pool(s,slot['kind'])
                scores=[score for score in scores if any(score in {x for values in registry.FIELDS[fid]['growth_recommendations'].values() for x in values} for fid in allowed)]
            e.require(bool(scores),'성장 대상에 연결되는 활성 전담 인물 필요')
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
                    primary_field_id=field,field_ids=[field],drawn_type=('policy_competition','actual_opposition')[rng.randrange(2)] if slot.get('event_type_draw_version')==1 or not slot.get('numbered_policy_version') else 'policy_competition',generation_stage='awaiting_situation')
        if slot.get('person_field_version')==2:slot['reporter_id']=e.dependency('인물분야').FIELDS[field]['person_id']
        e.dependency('정치사건').draw(s,slot)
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
        if slot.get('concept_review_required')==1:
            e.require(slot.get('concept_review',{}).get('version')==1,'대사 작성 전 review-event-concept 사전검수 필요')
        prepared=e.dependency('사건유형검수').prepare_situation(payload['situation'])
        # problem 원문이 공개 보고 대사다. 나머지는 짧은 내부 근거다.
        e.dependency('대사검수').validate_text(prepared['situation']['problem'])
        reporter=slot.get('reporter_id') if slot.get('person_field_version')==2 else payload['reporter_id']
        e.require('reporter_id' not in payload or payload['reporter_id']==reporter,'최초 분야 전담 보고자 변경 금지')
        e.person(s,reporter)
        slot.update(prepared,reporter_id=reporter,generation_stage='awaiting_responses' if slot.get('choice_opportunity_version')==2 else 'situation_fixed')
        if e.dependency('외교사건').is_free_action(slot):
            slot['generation_stage']='awaiting_diplomatic_action'
        elif e.dependency('정치사건').is_political(slot):
            slot['generation_stage']='awaiting_political_action'
    return e.atomic(state,'freeze-situation:'+payload['slot_id'],action)


def allocate_responses(state, slot, registry, rng, e):
    """효과 대상의 최소 배정 횟수 우선, 이후 연결 분야 균등 추첨."""
    kind=slot['kind']
    scores=growth_scores(state,kind)
    counts=state.setdefault('response_growth_allocations',{}).setdefault(kind,{})
    pool=registry.pool(state,kind)
    fields=[slot['primary_field_id']];targets=[];audit=[]
    for number in (2,3):
        candidates={score:[fid for fid in pool if fid not in fields and score in {x for values in registry.FIELDS[fid]['growth_recommendations'].values() for x in values}]
                    for score in scores}
        candidates={score:fids for score,fids in candidates.items() if fids and score not in targets}
        e.require(bool(candidates),'균등 배정 가능한 서로 다른 국정·전담 분야 부족·플레이어 결정 필요')
        # 같은 사건의 1번·2번 대상과의 중복은 가능한 경우 피한다.
        distinct={score:fids for score,fids in candidates.items() if slot.get('core_effect')!='growth' or score!=slot.get('core_target')}
        candidates=distinct or candidates
        lowest=min(counts.get(score,0) for score in candidates)
        least=[score for score in candidates if counts.get(score,0)==lowest]
        score=rng.choice(least);fid=rng.choice(candidates[score])
        audit.append({'number':number,'eligible_scores':list(candidates),'least_used_scores':least,'count_before':counts.get(score,0),'score':score,'field_id':fid})
        counts[score]=counts.get(score,0)+1;targets.append(score);fields.append(fid)
    slot.update(field_ids=fields,response_growth_targets=targets,response_allocation_audit=audit)


def draw_responses(state, payload, e):
    def action(s):
        slot=slot_for(s,payload['slot_id'],e)
        e.require(slot['generation_stage']=='situation_fixed','상황 고정 후 추가분야 최초1회만 추출')
        rng=random.Random(f'{s["seed"]}:responses-v1:{s["quarter_index"]}:{slot["id"]}')
        pool=GENERAL if slot['generation_version']==2 else tuple(list(range(1,18))+list(range(22,26)))
        if slot.get('person_field_version')==2:pool=e.dependency('인물분야').pool(s,slot['kind'])
        if slot.get('choice_opportunity_version')==1 and slot.get('person_field_version')==2:
            reviews=payload.get('reviews')
            e.require(isinstance(reviews,dict) and set(reviews)=={'2','3'},'2·3번 각각의 효과 실행가능성 reviews 필요')
            for number in (2,3):
                row=draw_choice(s,slot,number,reviews[str(number)],slot['field_ids'],rng,e)
                slot['choice_opportunities'].append(row)
                slot['field_ids'].append(row['field_id'])
        elif slot.get('response_allocation_version')==1 and slot.get('person_field_version')==2:
            allocate_responses(s,slot,e.dependency('인물분야'),rng,e)
        else:
            slot['field_ids']=[slot['primary_field_id']]+rng.sample([i for i in pool if i!=slot['primary_field_id']],2)
        slot['generation_stage']='awaiting_responses'
    return e.atomic(state,'draw-response-fields:'+payload['slot_id'],action)


def block(state, payload, e):
    def action(s):
        slot=slot_for(s,payload['slot_id'],e)
        e.require(slot['generation_stage']=='awaiting_responses' or (slot['generation_stage']=='awaiting_situation' and slot.get('concept_review_required')==1),'구상 검수 또는 대응안 작성 단계에서만 보류 가능')
        e.require(all(isinstance(payload.get(k),str) and payload[k].strip() for k in ('reason','alternatives')),'연결 불가 이유와 플레이어 처리 대안 필요')
        slot.update(generation_stage='awaiting_player_decision',generation_block={k:payload[k] for k in ('reason','alternatives')},generation_hold_report_required=True)
    return e.atomic(state,'block-generation:'+payload['slot_id'],action)


def hydrate(event, slot, e):
    """고정 원문을 재사용하고 호출자가 다른 사본을 보내면 거부한다."""
    if e.dependency('외교사건').is_free_action(slot):
        out=e.dependency('외교사건').hydrate_free_action(event,slot)
        e.require(out.get('free_action_version')==2 and [c['number'] for c in out.get('choices',[])]==[1],'외교 자유행동 논의 후 단일안 필요')
        return out
    if e.dependency('정치사건').is_political(slot):
        out=e.dependency('정치사건').hydrate(event,slot,e)
        e.require(out.get('free_action_version')==2 and out.get('free_action') is True,'정치 사건은 최초 자유행동 공개 후 단일안 완성 필요')
        e.require([c['number'] for c in out.get('choices',[])]==[1],'정치 자유행동은 완성된 단일1번만 공개')
        return out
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
    if slot.get('choice_opportunity_version')==2:
        e.dependency('공통사건생성').validate(out,slot,e)
        e.dependency('사건반복검수').validate_final_linkage(out,slot,e)
        e.dependency('사건반복검수').validate_difficulty(out,slot,e)
        return out
    if slot.get('generation_version')==2:
        first=out['choices'][0]
        e.require(first['effect_review']['primary']==slot['core_effect'],'1번은 추첨된 핵심 효과를 제공해야 함')
        if slot['core_effect']=='growth':
            e.require(any(matches_growth_target(t,slot['core_target'],slot) for t in first.get('growth_targets',[])),'1번 핵심 국정 성장 기회 누락')
        if slot['core_effect']=='diplomatic_attitude':
            e.require(first['effect_review'].get('country')==slot['core_target'],'추첨된 상대국 변경 금지')
        if slot['core_effect'] not in ('growth','diplomatic_attitude'):
            e.require(first['effect_review'].get('target')==slot['core_target'],'추첨된 개선 대상 변경 금지')
        out.update(generation_version=2,core_effect=slot['core_effect'],core_target=slot['core_target'])
        if slot.get('person_field_version')==2:out.update(person_field_version=2,person_field_catalog_hash=e.dependency('인물분야').signature())
        e.require(all('negative_removal' not in {c['effect_review']['primary'],*c['effect_review'].get('secondary',[])} for c in out['choices']),'부정치 해소는 사용자 지정 특별사건만')
    if slot.get('choice_opportunity_version')==1 and slot.get('person_field_version')==2:
        rows=slot['choice_opportunities']
        e.require(len(rows)==3 and len(set(slot['field_ids']))==3,'선택지별 효과·분야 추첨 완료 필요')
        for choice,row in zip(out['choices'],rows):
            e.require(choice['number']==row['number'] and choice['component_spec']['field_id']==row['field_id'],'선택지 추첨 순서·분야 변경 금지')
            review=choice['effect_review']
            e.require(review['primary']==row['effect'],'선택지별 추첨 효과 변경 금지')
            if row['effect']=='growth':
                targets=choice.get('growth_targets',[])
                e.require(len(targets)==1 and matches_growth_target(targets[0],row['target'],slot),'선택지별 추첨 성장 대상 변경 금지')
            else:
                key='country' if row['effect']=='diplomatic_attitude' else 'target'
                e.require(review.get(key)==row['target'],'선택지별 추첨 효과 대상 변경 금지')
        for key in ('choice_opportunity_version','choice_opportunities'):
            e.require(key not in out or out[key]==slot[key],'선택지별 추첨 기록 변경 금지')
            out[key]=copy.deepcopy(slot[key])
    if slot.get('response_growth_targets'):
        for choice,score in zip(out['choices'][1:],slot['response_growth_targets']):
            e.require(choice['effect_review']['primary']=='growth','2·3번 균등 배정 성장 효과 변경 금지')
            targets=choice.get('growth_targets',[])
            e.require(len(targets)==1 and matches_growth_target(targets[0],score,slot),'2·3번 배정 국정·거점 변경 금지')
        out.update(response_allocation_version=1,response_growth_targets=copy.deepcopy(slot['response_growth_targets']),response_allocation_audit=copy.deepcopy(slot['response_allocation_audit']))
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


def validate_deficit_choice(state, choice, slot, e):
    """활성 정책은 모든 신규 선택지에 적용하고 구형 비활성 일반 검수는 유지한다."""
    policy=e.dependency('현금운영')
    policy.validate(state,choice,e)
    if not policy.blocked(state,e) or slot.get('kind') not in ('regional','central'):
        return
    e.require(e.num(choice['cash_cost'])==0,'현금 음수: 일반 사건의 모든 선택지는 무료안이어야 함')
    spec=choice.get('project_spec',{}) if choice.get('mode')=='project' else {}
    e.require(not spec or all(e.num(v)==0 for v in spec.get('cash',{}).values()),'현금 음수: 장기사업의 등급별 유료 비용 금지')
    e.require(spec.get('project_type')!='construction' and not spec.get('facility_capacity') and not spec.get('public_facility'),'현금 음수: 신규 시설 구축안은 재원 확보 후 제시')
    for table in (choice.get('effects_by_grade',{}),spec.get('completion_effects_by_grade',{})):
        for effects in table.values():
            e.require(not any(x.get('kind')=='cash' and e.num(x.get('delta',0))<0 for x in effects),'현금 음수: 무료안의 직접 현금 지출 금지')

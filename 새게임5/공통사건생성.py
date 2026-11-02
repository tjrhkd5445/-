"""신규 v2 전용. 유형→공통 효과/대상→전 분야 배정→통합 상황. 과거 슬롯 불변."""
import copy
import random


def draw(state,slot,payload,e):
    g=e.dependency('사건생성절차');registry=e.dependency('인물분야')
    rng=random.Random(f'{state["seed"]}:common-opportunity-v2:{state["quarter_index"]}:{slot["id"]}')
    weights=g.OPPORTUNITY['event_weights'];reviews=copy.deepcopy(payload['reviews'])
    e.require(set(reviews)==set(weights),'공통 효과 6계열 가능 여부·근거 필요')
    eligible={}
    for kind,w in weights.items():
        r=reviews[kind]
        e.require(type(r.get('eligible')) is bool and bool(r.get('reason','').strip()),'효과별 가능 여부·근거 필요')
        if not r['eligible']:continue
        if kind=='facility' and e.num(state['cash'])<0:continue
        if kind=='political_influence' and slot['drawn_type']!='actual_opposition':continue
        if kind=='growth':
            targets=r.get('eligible_targets',g.growth_scores(state,slot['kind']))
            e.require(bool(targets) and len(targets)==len(set(targets)) and set(targets)<=set(g.growth_scores(state,slot['kind'])),'적격 성장 대상 목록 오류')
        else:e.require(bool(r.get('target','').strip()),'공통 핵심 대상 필요')
        if kind=='diplomatic_attitude':e.require(r['target'] in state['attitudes'] and bool(r.get('contact_basis','').strip()),'등록 국가·접촉 근거 필요')
        if kind=='population_inflow':e.require(bool(r.get('source_basis','').strip()) and bool(r.get('settlement_basis','').strip()),'외부 인구 출처·정착 근거 필요')
        eligible[kind]=w
    e.require(bool(eligible),'적격 주효과 없음·보류 필요')
    roll=rng.randrange(sum(eligible.values()))
    for kind,w in eligible.items():
        roll-=w
        if roll<0:break
    target=rng.choice(reviews[kind].get('eligible_targets',g.growth_scores(state,slot['kind']))) if kind=='growth' else reviews[kind]['target']
    slot.update(core_effect=kind,core_target=target,opportunity_review=reviews,opportunity_weights=eligible,
                field_ids=[],choice_opportunities=[],generation_stage='awaiting_situation')
    counts=state.setdefault('choice_effect_event_allocations',{});counts[kind]=counts.get(kind,0)+1
    pool=registry.pool(state,slot['kind']);assignments=None
    if kind=='political_influence':
        names=list(state['factions']);e.require(len(names)>=3,'정치 영향력에는 상대 외 두 파벌 필요')
        opponent=rng.choice(names);others=[n for n in names if n!=opponent]
        assignments=rng.sample(others,2);assignments.append(rng.choice(assignments));rng.shuffle(assignments)
        slot.update(opponent_faction=opponent,choice_factions=assignments)
    for number in (1,2,3):
        fields=[fid for fid in pool if fid not in slot['field_ids']]
        if assignments:
            fields=[fid for fid in fields if not registry.FIELDS[fid].get('country') and registry.proposer_faction(state,registry.FIELDS[fid]['person_id'])==assignments[number-1]]
        if not fields:
            slot.update(generation_stage='awaiting_player_decision',generation_block={'reason':'자격을 충족하는 서로 다른 분야 부족','alternatives':'추첨·배정 예약 보존, 사용자에게 보류 보고'})
            return
        counts=state.setdefault('choice_field_allocations',{});low=min(counts.get(str(fid),0) for fid in fields)
        least=[fid for fid in fields if counts.get(str(fid),0)==low];fid=rng.choice(least)
        counts[str(fid)]=low+1
        slot['field_ids'].append(fid);slot['choice_opportunities'].append(dict(number=number,effect=kind,target=target,field_id=fid,eligible_fields=fields,least_used_fields=least,count_before=low))
        if number==1:
            slot.update(primary_field_id=fid,reporter_id=registry.FIELDS[fid]['person_id'])
            # 정치 자유행동 전환은 1번만 예약하고 후속 두 분야를 뽑지 않는다.
            if kind!='political_influence':e.dependency('정치사건').draw(state,slot)
            if e.dependency('정치사건').is_political(slot):return
    # 어느 번호든 외교 분야가 있으면 외교 검토 진입. 비외교 분야만 있어도 명시 요청 가능.
    if kind!='political_influence' and (payload.get('diplomacy') is True or kind=='diplomatic_attitude' or any(fid==104 or str(fid) in e.dependency('외교사건').RULE['new_country_field_ids'] for fid in slot['field_ids'])):
        slot['diplomacy_review_available']=True
        if payload.get('diplomacy') is True or kind=='diplomatic_attitude':slot['generation_stage']='awaiting_diplomacy'


def validate(event,slot,e):
    foreign=event['type']=='actual_opposition' and bool(event.get('opponent',{}).get('country'))
    if slot.get('opponent_faction'):
        e.require(not foreign and event['opponent'].get('faction')==slot['opponent_faction'],'추첨 상대 파벌 유지 필요')
    if slot.get('core_effect')=='political_influence':e.require(not foreign,'정치 영향력은 국내 실제대항 전용')
    registry=e.dependency('인물분야')
    e.require(len(slot['field_ids'])==3 and len(set(slot['field_ids']))==3,'서로 다른 세 분야 필요')
    for c,row in zip(event['choices'],slot['choice_opportunities']):
        r=c['effect_review'];e.require(not r.get('secondary'),'신규 일반 사건은 보조 효과 추가 금지')
        e.require(r['primary']!='finance_rule','신규 일반 사건에서 재정구조 개선 제외')
        if foreign:
            e.require(slot.get('diplomacy_selection',{}).get('country')==event['opponent']['country'],'외국 실제대항은 추첨 외교 후보·상대국을 보존해야 함')
            e.require(r['primary']!='political_influence','외국 실제대항 정치 영향력 금지')
            continue
        e.require(r['primary']==slot['core_effect'],'공통 주효과 변경 금지')
        if r['primary']=='growth':
            e.require(len(c.get('growth_targets',[]))==1 and e.dependency('사건생성절차').matches_growth_target(c['growth_targets'][0],slot['core_target'],slot),'공통 성장 대상 변경 금지')
        else:e.require(r.get('country' if r['primary']=='diplomatic_attitude' else 'target')==slot['core_target'],'공통 핵심 대상 변경 금지')
    event.update(choice_opportunity_version=2,choice_opportunities=copy.deepcopy(slot['choice_opportunities']),core_effect=slot['core_effect'],core_target=slot['core_target'],person_field_version=2,person_field_catalog_hash=registry.signature())

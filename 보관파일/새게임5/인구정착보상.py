"""신규 인구 정착안의 공개 시점 고정 보상. 기존 저장 결과는 재생성하지 않는다."""
import copy
from fractions import Fraction
import json
from pathlib import Path

RULE=json.loads(Path(__file__).with_name('인구정착보상규칙.json').read_text())
VERSION=RULE['version']
BASIS_POINTS=RULE['basis_points']  # 0.1%, 0.3%


def prepare(state,event,slot,e):
    out=copy.deepcopy(event)
    for c in out.get('choices',[]):
        if c.get('effect_review',{}).get('primary')!='population_inflow':continue
        if c.get('population_reward'):
            validate(c,e)
            continue
        e.require(not out.get('status') and 'quarter' not in out,'기공개 인구 보상 재생성 금지')
        e.require(c.get('mode') in BASIS_POINTS,'인구 정착은 즉시형/장기목표형만 지원')
        nodes=state['countries']['조선']['nodes']
        config=c.get('population_settlement',{})
        ids=config.get('node_ids')
        if ids is None:
            ids=[slot['node_id']] if slot and slot.get('node_id') else list(nodes)
        e.require(isinstance(ids,list) and bool(ids) and len(ids)==len(set(ids)) and set(ids)<=set(nodes),'인구 정착 수혜 거점 오류')
        if slot and slot.get('kind')=='regional':e.require(ids==[slot['node_id']],'일반 지역 정착은 해당 거점만 수혜')
        if slot and slot.get('kind')=='central':e.require(set(ids)==set(nodes),'일반 중앙 정착은 전국 거점에 총량 배분')
        # 기작성 입력에서 출처 근거를 읽을 수 있지만 인원은 표준식과 일치해야 한다.
        raw=[x for table in (c.get('effects_by_grade',{}),c.get('project_spec',{}).get('completion_effects_by_grade',{})) for group in table.values() for x in group if x.get('kind')=='population_inflow']
        source={**(raw[0] if raw else {}),**config}
        country_fields={e.dependency('인물분야').FIELDS[fid].get('country') for fid in (slot or {}).get('field_ids',[]) if fid in e.dependency('인물분야').FIELDS}
        country_fields.discard(None)
        default_country=next(iter(country_fields)) if len(country_fields)==1 else RULE['default_source_country']
        source_country=source.get('source_country') or default_country
        source_basis=source.get('source_basis') or c['effect_review'].get('source_basis') or '외국에서 유입된 이민·귀환 인구'
        settlement_basis=source.get('settlement_basis') or c['effect_review'].get('settlement_basis') or '공개한 인구 정착 사업'
        e.require(isinstance(source_country,str) and source_country.strip() and source_country.strip()!='조선','국내 이동은 인구 보상에서 제외')
        bp=BASIS_POINTS[c['mode']];base_population=sum(nodes[i]['population'] for i in ids)
        success=int(Fraction(base_population*bp,len(ids)*10000))
        e.require(success>0,'기준 인구가 작아 성공 유입 인원이 1명 미만')
        group_id=config.get('inflow_id',out.get('id'))
        e.require(isinstance(group_id,str) and group_id.strip(),'인구 유입 식별자 필요')
        rows={g:[] for g in e.GRADES}
        for grade in e.SUCCESS:
            magnitude=e.dependency('효과선정').grade_magnitude(grade)
            total=int(Fraction(base_population*bp*magnitude,len(ids)*10000))
            each,remainder=divmod(total,len(ids))
            for index,nid in enumerate(ids):
                amount=each+(remainder if index==len(ids)-1 else 0)
                if amount:rows[grade].append(dict(kind='population_inflow',country='조선',node_id=nid,delta=amount,inflow_id=group_id+':population:'+nid,source_country=source_country,source_basis=source_basis,settlement_basis=settlement_basis,reason=c['effect_review']['reason']))
        empty={g:[] for g in e.GRADES}
        fill=e.dependency('표준성과표').fill_table
        if c['mode']=='project':
            spec=c.get('project_spec');e.require(isinstance(spec,dict),'장기 정착의 완료 난이도·대사 필요')
            e.require(spec.get('project_type') in (None,'objective'),'인구 정착은 장기목표형·구축형 불가')
            e.require(not any(k in spec for k in ('facility_capacity','public_facility','completion_capacity')),'인구 주효과에 시설·역량 보조 보상 금지')
            spec['project_type']=RULE['project_type'];c['cost_profile']=RULE['project_cost_profile']
            terms=e.COST_POLICY['project'][c['cost_profile']]
            c['cash_cost']=terms['cash']['base'];c['reward_kind']='유료즉시'
            spec['cash']=copy.deepcopy(terms['cash']);spec['duration']=copy.deepcopy(terms['duration'])
            fill(c,'effects_by_grade',empty);fill(spec,'completion_effects_by_grade',rows)
        else:
            c.update(cost_profile=RULE['immediate_cost_profile'],cash_cost=0,reward_kind='무료즉시')
            fill(c,'effects_by_grade',rows)
        c['population_reward']=dict(version=VERSION,node_ids=list(ids),populations={i:nodes[i]['population'] for i in ids},basis_points=bp,success_total=success,publication_quarter=state['quarter_index'],method='mean_population_then_equal_split',source_country=source_country,source_basis=source_basis,settlement_basis=settlement_basis,inflow_id=group_id)
        validate(c,e)
    return out


def validate(choice,e):
    r=choice.get('population_reward');e.require(isinstance(r,dict) and r.get('version')==VERSION,'인구 보상 스냅샷 필요')
    mode=choice['mode'];e.require(mode in BASIS_POINTS and r['basis_points']==BASIS_POINTS[mode],'인구 보상 기준 비율 변경 금지')
    ids=r['node_ids'];e.require(bool(ids) and len(ids)==len(set(ids)) and set(r['populations'])==set(ids),'인구 배분 스냅샷 오류')
    total_population=sum(r['populations'].values())
    if mode=='project':
        e.require(choice['project_spec']['project_type']=='objective','인구 정착은 장기목표형')
        e.require(not any(choice['effects_by_grade'].values()),'장기 인구는 착수 시 지급 금지')
        table=choice['project_spec']['completion_effects_by_grade']
    else:table=choice['effects_by_grade']
    for grade in e.GRADES:
        rows=table[grade];success=grade in e.SUCCESS
        expected=int(Fraction(total_population*r['basis_points']*e.dependency('효과선정').grade_magnitude(grade),len(ids)*10000)) if success else 0
        e.require(all(x['kind']=='population_inflow' for x in rows) and sum(x['delta'] for x in rows)==expected,'인구 등급별 총량/실패 0명 기준 불일치')
        amounts={x['node_id']:x['delta'] for x in rows}
        e.require(len(amounts)==len(rows) and set(amounts)<=set(ids),'인구 수혜 거점 중복/변경')
        each,remainder=divmod(expected,len(ids))
        e.require(all(amounts.get(nid,0)==each+(remainder if index==len(ids)-1 else 0) for index,nid in enumerate(ids)),'인구 균등 배분·잔여 총량 불일치')
        for x in rows:
            e.require(x['inflow_id']==r['inflow_id']+':population:'+x['node_id'] and all(x[k]==r[k] for k in ('source_country','source_basis','settlement_basis')),'인구 유입 출처·중복방지 식별자 변경 금지')

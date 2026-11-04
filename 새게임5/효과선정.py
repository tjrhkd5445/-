"""대응 행동 작성 후 효과 선정·지원 경로·중복을 검수한다. 추첨은 하지 않는다."""
import copy
from decimal import Decimal

VERSION=1
COMMON={'population_inflow','growth','cash','finance_rule','negative_removal','political_influence','facility','diplomatic_attitude','military_asset','military_service_reform'}


def require(ok,message):
    if not ok:raise ValueError(message)


def nonempty(value):return isinstance(value,str) and bool(value.strip())


def prepare(event):
    """신규 공개 입력만 정규화한다. 기공개 사건과 원장은 수정하지 않는다."""
    out=copy.deepcopy(event)
    for choice in out.get('choices',[]):
        review=choice.get('effect_review')
        require(isinstance(review,dict),'대응 행동 작성 후 effect_review 효과 선정 기록 필요')
        require(all(nonempty(review.get(k)) for k in ('direct_result','reason','nonduplication')),'직접 성과·효과 선정 근거·중복 검토 필요')
        primary=review.get('primary');secondary=review.get('secondary',[])
        require(isinstance(secondary,list) and len(secondary)==len(set(secondary)) and primary not in secondary,'보조 효과 중복 금지')
        kinds={primary,*secondary}
        require(kinds<=COMMON or kinds=={'dedicated'},'지원되지 않는 효과 후보·정보/조건/긍정역량/외국태도는 공통 보상 후보 아님')
        review['version']=VERSION
        if out.get('type')=='actual_opposition' and out.get('opponent',{}).get('country'):
            choice['foreign_attitude_version']=2
        if 'finance_rule' in kinds:
            rows=choice.get('project_spec',{}).get('completion_effects_by_grade',{}) if choice.get('mode')=='project' else choice['effects_by_grade']
            if any(e.get('parameter')=='civil_multiplier' for group in rows.values() for e in group):
                require(all(any(e.get('parameter')=='civil_multiplier' for e in rows[g]) for g in ('성공','대성공','초성공')),'운영비 개선 성공계열 계수 필요')
                choice['civil_savings_version']=2
                for grade,group in rows.items():
                    if grade not in ('성공','대성공','초성공'):
                        rows[grade]=[e for e in group if e.get('parameter')!='civil_multiplier']
                    else:
                        for effect in group:
                            if effect.get('parameter')=='civil_multiplier':
                                effect['stacking']='multiply'
                                effect['value']=str(Decimal(1)-Decimal('0.01')*grade_magnitude(grade))
                                effect['reason']='등급별 관청 민간운영비 절감·다음 정산부터·기존 운영비 계수에 곱하여 누적'
        if 'negative_removal' in kinds:
            spec=choice.get('project_spec')
            require(isinstance(spec,dict) and all(k in spec for k in ('cash','duration','completion_dc','completion_effects_by_grade')),'부정치 해소는 비용·기간·DC를 갖춘 장기 목표형 필요')
            choice.update(mode='project')
            spec['project_type']='objective'
            require(len(choice.get('growth_targets',[]))==1,'부정치 해소 완료 보상용 국정 한 분야 사전 지정 필요')
            spec['negative_removal_reward_version']=1
            # 착수 효과로 잘못 작성한 제거는 같은 등급의 완료 효과로 연결한다.
            for grade,effects in choice['effects_by_grade'].items():
                removals=[e for e in effects if e['kind']=='retire_negative_modifier']
                require(not removals or grade in ('성공','대성공','초성공'),'실패계열 부정치 제거 금지')
                for effect in removals:
                    target=spec['completion_effects_by_grade'][grade]
                    if effect not in target:target.append(effect)
                choice['effects_by_grade'][grade]=[e for e in effects if e['kind']!='retire_negative_modifier']
        choice['effect_selection_version']=VERSION
    out['effect_selection_version']=VERSION
    return out


def validate_choice(choice,event):
    """수치 자체는 기존 검수에 맡기고 실제 지급 경로와 선정 기록을 대조한다."""
    if not event.get('effect_selection_version'):return
    if choice.get('withdrawal_reward_profile'):
        require(event.get('withdrawal_transition') and event.get('diplomacy_selection',{}).get('rule',{}).get('withdrawal_outcome_rule'),'철회류 성과표의 일반 사건 유용 금지')
    review=choice['effect_review'];kinds={review['primary'],*review.get('secondary',[])}
    immediate=choice['effects_by_grade']
    completion=choice.get('project_spec',{}).get('completion_effects_by_grade',{}) if choice['mode']=='project' else {}
    all_effects=[e for rows in (immediate,completion) for group in rows.values() for e in group]
    # 공개된 손실은 보상 후보가 아니다. 기존 직접효과 검수와 비용 사전검사는 유지한다.
    costs=[e for e in all_effects if e['kind'] in ('cash','attitude','score') and Decimal(str(e['delta']))<0]
    effects=[e for e in all_effects if e not in costs]
    present=set()
    if choice['growth_targets']:present.add('growth')
    if choice.get('project_spec',{}).get('negative_removal_reward_version'):
        require('negative_removal' in kinds and len(choice['growth_targets'])==1,'부정치 해소 완료 보상은 국정 한 분야만 지정')
        present.discard('growth')
    for kind,label in [('cash','cash'),('finance_rule','finance_rule'),('retire_negative_modifier','negative_removal')]:
        if any(e['kind']==kind for e in effects):present.add(label)
    if 'population_inflow' in kinds:
        require(any(e['kind']=='population_inflow' for e in effects),'실제 외부 인구 유입 효과 필요')
        require(not choice['growth_targets'],'인구 주효과에 성장 보상 추가 금지')
        for table in (immediate,completion):
            require(not any(e['kind']=='population_inflow' for grade,group in table.items() if grade not in ('성공','대성공','초성공') for e in group),'실패계열 외부 인구 지급 금지')
        present.add('population_inflow')
    if 'political_influence' in kinds:
        require(event['type'] in ('policy_competition','actual_opposition') and not event.get('opponent',{}).get('country'),'정치 영향력 확대는 국내 D10 대항만 지원')
        present.add('political_influence')
    if 'military_service_reform' in kinds:
        require(bool(choice.get('project_spec',{}).get('service_reform')),'군역 시범 제도 명세 필요')
        require(kinds=={'military_service_reform'},'군역 시범은 독립 효과 필요')
        present.add('military_service_reform')
    if 'military_asset' in kinds:
        require(bool(choice.get('project_spec',{}).get('military_asset') or choice.get('army_action')),'군사 자산 사업 명세 필요')
        present.add('military_asset')
    require(not choice.get('project_spec',{}).get('military_asset') or kinds=={'military_asset'},'군사 자산은 독립 효과로 선정 필요')
    if choice.get('project_spec',{}).get('university'):
        require(kinds=={'facility'} and not choice['growth_targets'] and not effects,'대학 공통 기반의 독립 보상 금지')
        return  # 학부별 시설·성장 경로는 대학설립.validate에서 개별 검수
    if 'facility' in kinds:
        spec=choice.get('project_spec',{});item=spec.get('facility_capacity',{})
        require(choice['mode']=='project' and spec.get('project_type')=='construction','시설은 장기 구축형 필요')
        require(bool(choice['growth_targets']) and len(choice['growth_targets'])==1,'시설은 직접 성장 대상 하나 필요')
        require(item.get('kind')=='facility' and item.get('country')=='조선' and type(item.get('field_id')) is int and (1<=item['field_id']<=32 or 101<=item['field_id']<=143) and type(item.get('modifier')) is int and item['modifier']>0 and nonempty(item.get('name')) and nonempty(item.get('field_name')),'시설 귀속 역량·양수 보정·이름 사전 공개 필요')
        require(all(nonempty(spec.get(k)) for k in ('facility_location','facility_scale','facility_technology','facility_operation')),'시설 입지·규모·기술·운영비와 운영 조건 공개 필요')
        require(not any(e['kind'] in ('cash','finance_rule') for e in effects) and 'public_facility' not in spec,'시설 기본 효과는 역량+성장이며 수익 중복 지급 금지')
        present.discard('growth');present.add('facility')
    if 'diplomatic_attitude' in kinds:
        if event.get('opponent',{}).get('country'):
            require(choice.get('foreign_action')=='협상' and event['opponent']['country']==review.get('country'),'태도 개선은 해당 상대국과의 협상만 허용')
        require(nonempty(review.get('country')) and nonempty(review.get('contact_basis')),'상대국·실제 접촉 경로 필요')
        require(any(e['kind']=='attitude' and Decimal(str(e['delta']))>0 for e in effects),'태도 개선 양수 효과 필요')
        for rows in (immediate,completion):
            for grade,group in rows.items():
                for effect in group:
                    if effect['kind']=='attitude' and Decimal(str(effect['delta']))>=0:
                        require(effect['country']==review['country'] and Decimal(str(effect['delta']))>=0,'선정 상대국 태도 개선만 허용')
                        require(grade in ('성공','대성공','초성공') or Decimal(str(effect['delta']))==0,'실패 태도 개선 금지')
        require(not choice['growth_targets'],'외교 태도에 국정 성장 자동 추가 금지')
        present.add('diplomatic_attitude')
    if kinds=={'dedicated'}:
        require(nonempty(review.get('dedicated_basis')),'전용 효과는 기존 처리 경로와 제한 근거 필요')
        require(all(e['kind'] in ('dismissal','investigation_unit','score','register_attitude') for e in effects),'전용 경로로 공통 보상 검수를 우회할 수 없음')
        foreign_attitude_only=(event.get('type')=='actual_opposition' and bool(event.get('opponent',{}).get('country'))
                               and choice.get('foreign_action') in ('강경','협상','회피')
                               and not all_effects and not choice['growth_targets']
                               and not choice.get('project_spec',{}).get('public_facility') and not choice.get('cooperation_frozen'))
        institutional_completion=(choice.get('mode')=='project'
                                  and choice.get('project_spec',{}).get('project_type')=='objective'
                                  and bool(choice.get('project_spec',{}).get('completion_capacity'))
                                  and not all_effects and not choice['growth_targets'])
        require(foreign_attitude_only or institutional_completion or any(e['kind'] in ('dismissal','investigation_unit','score','register_attitude') for e in all_effects) or 'public_facility' in choice.get('project_spec',{}) or bool(choice.get('cooperation_frozen')),'전용 효과의 실제 지원 경로 필요')
    else:
        require(kinds==present,'선정 효과와 실제 지급 경로 불일치·자동 효과를 별도 보상으로 중복 지정 금지')
        require(all(e['kind'] in ('cash','finance_rule','retire_negative_modifier','attitude','population_inflow') for e in effects),'전용 효과/외국태도는 공통 보상으로 추가 금지')
    require(not any(e['kind']=='attitude' for e in effects) or 'diplomatic_attitude' in kinds,'태도 개선 효과 선정 필요')
    if 'cash' in kinds:
        require(nonempty(review.get('cash_source')) and review.get('cash_not_already_counted') is True,'현금 재원·기존 현금/정산에 미포함 확인 필요')
        require(any(e['kind']=='cash' and Decimal(str(e['delta']))>0 for e in effects),'현금 보상은 양수 지급 효과 필요')
    removals=[e for e in effects if e['kind']=='retire_negative_modifier']
    if removals:
        require(choice['mode']=='project' and choice['project_spec']['project_type']=='objective','부정치 제거는 장기 목표형만 지원')
        require(not any(e['kind']=='retire_negative_modifier' for group in immediate.values() for e in group),'착수 시 부정치 제거 금지')
        require(not any(e['kind']=='retire_negative_modifier' for g,group in completion.items() if g not in ('성공','대성공','초성공') for e in group),'완료 실패계열 제거 금지')
        targets=[{e['modifier_id'] for e in completion[g] if e['kind']=='retire_negative_modifier'} for g in ('성공','대성공','초성공')]
        require(bool(targets[0]) and all(ids==targets[0] for ids in targets),'완료 성공 이상에 동일한 대상 부정치 제거 필요')


def faction_multiplier(event,choice):
    """정치 효과의 확대 이전은 기본 이전을 대체한다. 기존 사건은 항상 1배."""
    if not event.get('effect_selection_version'):return 1
    review=choice['effect_review']
    return 2 if 'political_influence' in {review['primary'],*review.get('secondary',[])} else 1


def completion_growth(choice,grade):
    """신규 부정치 해소의 성장 기준등급·부호. 기존 공개본은 보존한다."""
    if choice.get('withdrawal_reward_profile'):
        return '성공',choice['withdrawal_reward_profile']['grades'][grade]['growth_success_units']
    if choice.get('project_spec',{}).get('negative_removal_reward_version')==1:
        if grade in ('성공','실패'):return '성공',0
        return '성공',1 if grade in ('대성공','초성공') else -1
    return grade,1


def grade_magnitude(grade):
    return 3 if grade.startswith('초') else 2 if grade.startswith('대') else 1


def foreign_attitude_delta(action,grade,version=2):
    if version<2:
        return -1 if action=='강경' else 1 if action=='협상' and grade in ('성공','대성공','초성공') else 0
    amount=grade_magnitude(grade)
    if action=='회피':return 0
    if action=='강경':return -amount
    return amount if grade in ('성공','대성공','초성공') else -amount

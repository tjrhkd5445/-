"""명시적으로 선택한 표준 성과표를 기존 사건 입력으로 펼친다. 저장·추첨 없음."""
import copy
from decimal import Decimal, InvalidOperation

VERSION=1
CIVIL_REASON='등급별 관청 민간운영비 절감·다음 정산부터·기존 운영비 계수에 곱하여 누적'


def require(ok,message):
    if not ok:raise ValueError(message)


def fixed_number(value,expected):
    try:return not isinstance(value,bool) and Decimal(str(value))==Decimal(expected)
    except (InvalidOperation,ValueError,TypeError):return False


def fill_table(owner,key,expected):
    previous=owner.get(key)
    if previous is not None:
        require(isinstance(previous,dict) and set(previous)==set(expected),'성과표는 6등급 전체 필요: '+key)
        # 빈 입력틀은 채우되 이미 작성한 표는 완전히 일치할 때만 허용한다.
        require(all(isinstance(rows,list) for rows in previous.values()),'등급별 효과는 목록: '+key)
        require(all(not rows for rows in previous.values()) or previous==expected,'수동 효과표와 표준 성과표 충돌: '+key)
    owner[key]=copy.deepcopy(expected)


def expand(event,e,state=None):
    out=copy.deepcopy(event)
    if state is not None:
        slot=next((s for s in state.get('schedule',[]) if s['id']==out.get('slot_id')),None)
        out=e.dependency('인구정착보상').prepare(state,out,slot,e)
    for c in out.get('choices',[]):
        profile=c.get('outcome_profile')
        if profile is None:continue
        require(not out.get('status') and 'quarter' not in out,'기공개·저장 사건의 성과표 재생성 금지')
        require(isinstance(profile,dict) and type(profile.get('version')) is int and profile['version']==VERSION,'지원하지 않는 성과표 버전')
        kind=profile.get('type');review=c.get('effect_review',{})
        require(isinstance(review,dict) and all(isinstance(review.get(k),str) and review[k].strip() for k in ('direct_result','reason','nonduplication')),'성과표 생성 전 직접 성과·근거·중복 검토 필요')
        require(not review.get('secondary'),'복합 효과는 수동 입력 유지')
        empty={g:[] for g in e.GRADES}
        if kind=='civil_operating_cost':
            require(set(profile)<={'type','version','target','base_value','success_step'},'운영비 성과표 미지원 입력')
            require(profile.get('target','civil_multiplier')=='civil_multiplier','운영비 개선 대상은 civil_multiplier')
            require(fixed_number(profile.get('base_value','1'),'1') and fixed_number(profile.get('success_step','0.01'),'0.01'),'표준 운영비 기준값은 1·등급 간격은 0.01')
            require(review.get('primary')=='finance_rule' and not c.get('growth_targets'),'운영비 표준표는 finance_rule 단독 효과')
            rows=copy.deepcopy(empty)
            for grade in e.SUCCESS:
                amount=e.dependency('효과선정').grade_magnitude(grade)
                rows[grade]=[{'kind':'finance_rule','parameter':'civil_multiplier','stacking':'multiply','value':str(Decimal(1)-Decimal('0.01')*amount),'delta':0,'reason':CIVIL_REASON}]
            if c.get('mode')=='project':
                spec=c.get('project_spec');require(isinstance(spec,dict),'장기사업 조건 필요')
                fill_table(c,'effects_by_grade',empty)
                fill_table(spec,'completion_effects_by_grade',rows)
            else:
                require(c.get('mode')=='immediate','즉시/장기 유형을 먼저 지정해야 함')
                fill_table(c,'effects_by_grade',rows)
            c['civil_savings_version']=2
        elif kind=='negative_removal':
            require(set(profile)=={'type','version','target'} and isinstance(profile['target'],str) and profile['target'].strip(),'부정치 제거 대상 ID 필요')
            require(review.get('primary')=='negative_removal','부정치 제거 효과 선정 불일치')
            require(c.get('mode') in (None,'project'),'부정치 제거는 장기 목표형만 지원')
            spec=c.get('project_spec')
            relative=state is not None and e.dependency('상대판정').active(state)
            required=('cash','duration','completion_level','completion_reason','result_speech') if relative else ('cash','duration','completion_dc','result_speech')
            require(isinstance(spec,dict) and all(k in spec and spec[k] is not None for k in required),'부정치 제거의 비용·기간·완료 요구 수준(구규칙 DC)·완료 대사를 먼저 작성해야 함')
            require(spec.get('project_type') in (None,'objective'),'부정치 제거는 장기 목표형만 지원')
            require(len(c.get('growth_targets',[]))==1,'완료 보상용 국정 한 분야 필요')
            c['mode']='project';spec['project_type']='objective'
            effect={'kind':'retire_negative_modifier','modifier_id':profile['target'],'delta':0,'reason':review['reason']}
            if state is not None:
                e.validate_direct(state,effect)
                e.target(state,c['growth_targets'][0])
            fill_table(c,'effects_by_grade',empty)
            fill_table(spec,'completion_effects_by_grade',{g:[effect] if g in e.SUCCESS else [] for g in e.GRADES})
            # 성장 ±A와 초등급 역량은 기존 실행 경로에서 한 번만 계산한다.
            spec['negative_removal_reward_version']=1
        else:raise ValueError('지원하지 않는 표준 성과표 유형')
        c['outcome_profile_version']=VERSION
    return e.dependency('현금보상').prepare(state,out,e) if state is not None else out

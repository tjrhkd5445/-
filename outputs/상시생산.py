"""사용자 승인 생산량 산식. 확정된 등급을 받아 계산만 하며 추첨·저장은 하지 않는다."""
from 게임자료 import RecoveryRequired
from fractions import Fraction

def production_status(state,project=None):
    if state['production'].get('paid') is False:return '다음 생산주기 자금 대기'
    return f"상시 생산 중 · 생산력 {state['production']['capacity_percent']}%"

def apply_capacity_upgrade(state,new_percent,authorization):
    if not authorization or new_percent<0:raise ValueError('명시 생산력 변경 승인 필요')
    state['production']['capacity_percent']=new_percent

def evaluate_annual_production(state,player_die):
    """해당 연간주기의 성패만 계산한다. 주사위 추첨·장비인수·자금차감·저장은 별도."""
    from 판정지원 import mechanical_basis,grade
    policy=state['production']['annual_judgment'];period=state['period']
    if period['quarter']!=policy['quarter'] or state['production']['next_settlement']!=f"{period['year']}년{period['quarter']}분기":raise ValueError('정기생산 검증 시점 아님')
    if not state['production']['paid']:raise ValueError('미납 생산주기 검증 불가')
    if type(player_die) is not int or not 1<=player_die<=20:raise ValueError('생산 성패 주사위는 D20')
    people=[p for p in state['portraits'] if p.get('office')==policy['responsible_office']]
    if len(people)!=1 or not people[0].get('faction'):raise ValueError('담당 군부대신·파벌 확인 필요')
    basis={'national_fields':policy['national_fields'],'political_faction':people[0]['faction']}
    bonuses=mechanical_basis(state,basis);total=player_die+sum(bonuses.values())
    return {'interaction_type':'nonopposed','reporter':people[0]['name'],'player_die':player_die,'player_basic_bonuses':bonuses,
            'player_bonus_sum':sum(bonuses.values()),'player_final':total,'dc':policy['dc'],'grade':grade(total-policy['dc']),
            'explicit_bonuses_readded':False}

def unified_annual_output(state,grade):
    p=state['production']
    if p.get('baseline_output') is None or p.get('fractional_progress') is None:raise RecoveryRequired('승인 생산 기준·진척 없음')
    if not p.get('paid'):raise ValueError('자금 미납 생산주기는 인수할 수 없음')
    if grade not in p['grade_multipliers']:raise ValueError('생산 등급 미등록')
    allocation=p['allocation'];weight=sum(allocation)
    if len(allocation)!=3 or any(x<0 for x in allocation) or weight<=0:raise ValueError('생산 배분 오류')
    quantities={};progress={}
    for i,keys in enumerate([['tank'],['fighter','bomber'],['destroyer','cruiser','battleship']]):
        budget=Fraction(str(p['annual_budget']))*Fraction(allocation[i],weight)
        for key in keys:
            carry=Fraction(str(p['fractional_progress'][key]))
            if not 0<=carry<1:raise ValueError('소수 진척은0이상1미만')
            total=Fraction(str(p['baseline_output'][key]))*budget*Fraction(str(p['capacity_percent']))/100*Fraction(p['grade_multipliers'][grade])+carry
            whole=total.numerator//total.denominator
            quantities[key]=whole;progress[key]=str(total-whole)
    return {'grade':grade,'quantities':quantities,'fractional_progress':progress,'national_growth_eligible':grade in ['성공','대성공','초성공']}

annual_output=unified_annual_output

def production_reward_sides(state,grade):
    return state['rules']['production_national_reward']['dice_sides'][grade]

def production_national_effects(state,grade,deliveries,die_value=None):
    """전체 생산에 확정된 성과 주사위값1개만 사용. 수량·진척에는 영향을 주지 않는다."""
    rule=state['rules']['production_national_reward'];groups=rule['equipment_by_field']
    known={key for keys in groups.values() for key in keys}
    if any(k not in known or type(v) is not int or v<0 for k,v in deliveries.items()):raise ValueError('완성 인수 수량은 등록 장비의0이상 정수')
    effects={field:0 for field in groups};sides=production_reward_sides(state,grade)
    eligible=[field for field,keys in groups.items() if any(deliveries.get(k,0)>0 for k in keys)]
    if not sides or not eligible:
        if die_value is not None:raise ValueError('성과 추첨 없는 생산 결과에 주사위값 입력 금지')
        return effects
    if type(die_value) is not int or not 1<=die_value<=sides:raise ValueError('승인 생산 성과 주사위값1개 필요')
    for field in eligible:effects[field]=die_value
    return effects

def settle_production_scores(state,grade,deliveries,die_value=None):
    """동일 원변동에 각 군의 기존 감쇠·잔여 적용. 입력 원장은 수정하지 않는다."""
    import copy
    from 수치효과 import apply_national
    result=copy.deepcopy(state);changes=[]
    for field,raw in production_national_effects(state,grade,deliveries,die_value).items():
        if raw:
            result,change=apply_national(result,field,raw);changes.append(change)
    return result,changes

def allocate_delivered_ships(state,deliveries):
    raise RecoveryRequired('함대별 편제·정원 미복구. 보유재고와 편제를 임의 합산하지 않습니다')


def project_view(state,project):
    """화면에 필요한 생산사업 값만 원장에서 계산. 저장/동기화 없음."""
    if project.get('project_type')=='war_campaign':
        if project.get('fronts'):
            progress=' · '.join(f"{f['label']} {len(f['completed_stages'])}/{len(f['stages'])}" for f in project['fronts'])
            return {**project,'phase':project['status']+' · '+progress+f" · 공유 지속력{project.get('attacker_endurance',6)}",'due':'모든 단계 완료 시'}
        return {**project,'phase':project['status']+f" · {'적 공격 ' if project.get('attacker_side')=='enemy' else ''}{len(project['completed_stages'])}/{len(project['stages'])}단계 완료 · 공격자 지속력{project.get('attacker_endurance',6)}",'due':'모든 단계 완료 시'}
    if project.get('project_type')!='recurring_production':return project
    p=state['production']
    return {**project,'phase':production_status(state),'due':p['next_settlement']}

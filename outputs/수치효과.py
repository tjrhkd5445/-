"""잔여·비용·기간·동일량 파벌이전 공통 함수. 미복구 보상표를 추측하지 않는다."""
import copy
import math
from 게임자료 import require_number,RecoveryRequired

SUCCESS=('성공','대성공','초성공')

def signed_change(before,carry,raw,factor,maximum=None):
    for v,k in [(before,'현재점수'),(carry,'누적잔여'),(raw,'원변동'),(factor,'감쇠')]:require_number(v,k)
    total=carry+raw*factor;delta=math.trunc(round(total,10));after=max(0,before+delta)
    if maximum is not None:after=min(maximum,after)
    remainder=round(total-delta,10)
    if after!=before+delta:remainder=0
    return after,remainder,after-before

def attenuation(score):
    require_number(score,'감쇠 기준점수')
    return 1 if score<200 else .75 if score<300 else .5 if score<400 else .25

def apply_national(state,field,raw):
    result=copy.deepcopy(state);before=result['national'][field]
    carry=result['score_change_carry']['national'].get(field)
    after,remainder,delta=signed_change(before,carry,raw,attenuation(before))
    result['national'][field]=after;result['score_change_carry']['national'][field]=remainder
    if after>=result['score_ceiling']:result['score_ceiling']+=100
    return result,{'target':field,'before':before,'after':after,'change':delta}

def transfer_faction(state,gain,lose,amount):
    if gain==lose:return copy.deepcopy(state),[]
    if type(amount) is not int or amount<0:raise ValueError('이전량은0이상 정수')
    result=copy.deepcopy(state);groups={x['name']:x for x in result['factions']}
    if gain not in groups or lose not in groups:raise ValueError('미등록 파벌')
    actual=min(amount,groups[lose]['score'],100-groups[gain]['score']);changes=[]
    for name,delta in [(gain,actual),(lose,-actual)]:
        before=groups[name]['score'];groups[name]['score']+=delta
        changes.append({'target':name,'before':before,'after':groups[name]['score']})
    assert sum(x['score'] for x in result['factions'])==100
    return result,changes

def project_start_adjustment(cash,schedule,grade):
    sign=-1 if grade in SUCCESS else 1
    remaining={'초성공':2,'대성공':1,'성공':0,'실패':0,'대실패':1,'초실패':2}[grade]
    totals={}
    for name,item in [('schedule',schedule),('cash',cash)]:
        if not item['min']<=item['base']<=item['max']:raise ValueError('최소/기본/최대 범위 오류')
        room=item['base']-item['min'] if sign==-1 else item['max']-item['base']
        amount=min(remaining,room);remaining-=amount;totals[name]=item['base']+sign*amount
    return totals

def pay(state,cost,reserve_authorized=False,debt_authorized=False):
    if type(cost) is not int or cost<0:raise ValueError('현금 지출은0이상 정수')
    result=copy.deepcopy(state);before=result['national']['현금'];withdrawn=0
    if cost>before and reserve_authorized:
        withdrawn=min(result['reserve']['score'],cost-before)
        result['reserve']['score']-=withdrawn;result['national']['현금']+=withdrawn
    if cost>result['national']['현금'] and not debt_authorized:raise ValueError('승인된 재원이 부족합니다')
    result['national']['현금']-=cost
    return result,{'before':before,'cost':cost,'after':result['national']['현금'],'reserve_withdrawn':withdrawn}

def reward_sides(state,grade,kind='immediate_free',duration_quarters=None):
    rules=state['rules']['improvement13']
    if kind not in ['immediate_free','immediate_paid','project_completion']:raise ValueError('성과 유형 미등록')
    table=rules.get('burden_reward_table')
    if table is None:raise RecoveryRequired('승인 성과표 없음')
    if kind=='project_completion':
        if type(duration_quarters) is not int or duration_quarters<1:raise ValueError('착수 확정기간 필요')
    if grade in table['loss']:return table['loss'][grade]
    if kind!='project_completion':return table[kind][grade]
    for band in rules['long_completion_reward_table']:
        if duration_quarters>=band['min_quarters'] and (band['max_quarters'] is None or duration_quarters<=band['max_quarters']):return band[grade]
    raise ValueError('장기 성과 구간 누락')

def choice_reward_sides(state,grade,choice,duration_quarters=None):
    """공개 때 고정한 성과 유형만 사용. 실제 기본지출0·추가예산으로 유형을 바꾸지 않는다."""
    kind=choice.get('reward_kind')
    if kind not in ['immediate_free','immediate_paid','project_completion']:raise ValueError('선택 전 고정한 reward_kind 필요')
    if choice.get('burden_profile') is not None and grade in SUCCESS and kind!='project_completion':
        from 부담보상 import sides
        return sides(state,grade,choice['burden_profile'])
    return reward_sides(state,grade,kind,duration_quarters)

def apply_foreign_annual_growth(state):
    """승인 배분표의 해당연도1분기 성장만 계산·중복 정산 차단. 원장은 수정하지 않는다."""
    policy=state['rules']['foreign_annual_growth'];year=state['period']['year']
    if state['period']['quarter']!=policy['quarter'] or year<policy['effective_year']:raise ValueError('공군 포함 외국 성장 정산 시점 아님')
    if state['annual_context']['last_q1_year']>=year:raise ValueError('이미 처리한 연간 외국 성장')
    result=copy.deepcopy(state);changes=[]
    for foreign in result['foreign']:
        country=foreign['country'];allocations=policy['allocations'][country]
        if sum(allocations.values())!=policy['country_totals'][country]:raise ValueError('외국 성장 총량 변경')
        if any(type(raw) is not int or raw<0 for raw in allocations.values()):raise ValueError('외국 원성장 배분 오류')
        scores=foreign['scores'];carry=result['score_change_carry']['foreign_national'][country];rows=[]
        for field,raw in allocations.items():
            before=scores[field]
            after,remainder,delta=signed_change(before,carry[field],raw,attenuation(before))
            scores[field]=after;carry[field]=remainder
            rows.append({'target':field,'before':before,'after':after,'change':delta})
        foreign['scores_as_of']=str(year)+'년1분기'
        changes.append({'country':country,'changes':rows})
    result['annual_context'].update(year=year,last_q1_year=year,growth_allocations=copy.deepcopy(policy['allocations']))
    return result,changes

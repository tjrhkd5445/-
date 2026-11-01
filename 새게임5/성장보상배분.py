"""단일 사업의 성장 보상 총량을 고정 지역에 균등 배분한다."""
import copy
from decimal import Decimal, localcontext

VERSION=1


def prepare(choice, state=None, slot=None):
    """신규 다거점 동일 분야 안은 비용 한 번·성장 총량 균등 배분으로 고정한다."""
    rows=choice.get('growth_targets',[])
    if state is not None and slot and slot.get('kind')=='central' and rows and all(t.get('scope')=='node' and t.get('country')=='조선' for t in rows):
        require(len({t['score'] for t in rows})==1,'중앙 공통 국정은 한 분야 총량만 배분')
        if choice.get('growth_distribution',{}).get('version')==3:return
        choice['growth_targets']=[copy.deepcopy(rows[0])]
        choice['growth_distribution']={'version':3,'method':'equal','coverage':'nationwide',
            'node_ids':list(state['countries']['조선']['nodes']),
            'basis':'중앙 사건 공통 국정 성장 총량을 전국 거점에 균등 배분하며 비용·기간 참여거점은 1개로 계산합니다.'}
        return
    if choice.get('growth_distribution'):return
    if len(rows)<2 or any(t.get('scope')!='node' for t in rows):return
    if len({(t['country'],t['score']) for t in rows})!=1:return
    ids=[t['node_id'] for t in rows]
    require(len(ids)==len(set(ids)),'다거점 성장 대상 중복')
    choice['growth_targets']=[copy.deepcopy(rows[0])]
    choice['growth_distribution']={'version':2,'method':'equal','coverage':'affected_regions',
        'node_ids':ids,'basis':'동일 사업의 비용은 한 번 지출하고 성장 총량은 참여거점 수로 나눈다. 기간의 기존 거점 배수는 유지한다.'}

def require(ok,message):
    if not ok:raise ValueError(message)


def validate(state,choice,*,publication=False):
    spec=choice.get('growth_distribution')
    if spec is None:return
    require(isinstance(spec,dict) and set(spec)=={'version','method','coverage','node_ids','basis'},'성장 배분 입력: version/method/coverage/node_ids/basis 필요')
    require(type(spec['version']) is int and spec['version'] in (1,2,3) and spec['method']=='equal','성장 총량 배분은 version1/2/3·균등 배분만 지원')
    require(spec['coverage'] in ('nationwide','affected_regions') and isinstance(spec['basis'],str) and bool(spec['basis'].strip()),'성장 적용 범위와 배분 근거 필요')
    project=choice.get('project_spec',{})
    if spec['version']==1:
        require(choice.get('mode')=='project' and project.get('project_type')=='objective' and project.get('negative_removal_reward_version')==1,'version1 총량 배분은 부정치 해소 장기 목표형만 지원')
    else:
        require(choice.get('mode') in ('project','immediate'),'version2 총량 배분은 즉시형·장기사업만 지원')
    targets=choice.get('growth_targets',[])
    require(len(targets)==1 and targets[0].get('scope')=='node','배분 보상은 지역 국정 한 분야 기준값 필요')
    target=targets[0];country=state['countries'][target['country']]
    if spec['version']==3:
        require(target['country']=='조선' and spec['coverage']=='nationwide','중앙 배분은 조선 전국 공통 국정만 지원')
    ids=spec['node_ids']
    require(isinstance(ids,list) and bool(ids) and all(isinstance(i,str) for i in ids) and len(ids)==len(set(ids)),'배분 대상 거점ID 누락·중복')
    require(target['node_id'] in ids and set(ids)<=set(country['nodes']),'배분 대상은 기준 국가의 실제 거점이어야 함')
    if publication and spec['coverage']=='nationwide':require(set(ids)==set(country['nodes']),'전국 배분은 공개 시 전체 거점을 고정해야 함')


def targets(state,choice):
    validate(state,choice)
    if 'growth_distribution' not in choice:return choice['growth_targets']
    base=choice['growth_targets'][0]
    return [dict(copy.deepcopy(base),node_id=node) for node in choice['growth_distribution']['node_ids']]


def amounts(total,count):
    require(type(count) is int and count>0,'배분 지역 수는 양수')
    with localcontext() as ctx:
        ctx.prec=40
        total=Decimal(str(total));each=total/Decimal(count)
        rows=[each]*(count-1)
        rows.append(total-sum(rows,Decimal(0)))
        return rows

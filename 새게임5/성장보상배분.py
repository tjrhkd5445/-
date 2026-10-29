"""전국 부정치 해소의 단일 성장 보상 총량을 고정 지역에 균등 배분한다."""
import copy
from decimal import Decimal, localcontext

VERSION=1

def require(ok,message):
    if not ok:raise ValueError(message)


def validate(state,choice,*,publication=False):
    spec=choice.get('growth_distribution')
    if spec is None:return
    require(isinstance(spec,dict) and set(spec)=={'version','method','coverage','node_ids','basis'},'성장 배분 입력: version/method/coverage/node_ids/basis 필요')
    require(type(spec['version']) is int and spec['version']==VERSION and spec['method']=='equal','성장 총량 배분은 version1·균등 배분만 지원')
    require(spec['coverage'] in ('nationwide','affected_regions') and isinstance(spec['basis'],str) and bool(spec['basis'].strip()),'성장 적용 범위와 배분 근거 필요')
    project=choice.get('project_spec',{})
    require(choice.get('mode')=='project' and project.get('project_type')=='objective' and project.get('negative_removal_reward_version')==1,'총량 배분은 부정치 해소 장기 목표형만 지원')
    targets=choice.get('growth_targets',[])
    require(len(targets)==1 and targets[0].get('scope')=='node','배분 보상은 지역 국정 한 분야 기준값 필요')
    target=targets[0];country=state['countries'][target['country']]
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

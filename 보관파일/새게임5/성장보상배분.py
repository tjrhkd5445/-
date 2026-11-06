"""단일 사업의 성장 보상 총량을 고정 지역에 균등 배분한다."""
import copy
from decimal import Decimal, localcontext

VERSION=1


def prepare(choice, state=None, slot=None):
    """신규 다거점 동일 분야 안은 비용 한 번·성장 총량 균등 배분으로 고정한다."""
    rows=choice.get('growth_targets',[])
    # 공개 경로에서만 새 계약을 고정한다. 기존 저장 선택지는 변경하지 않는다.
    choice['total_terms_version']=1
    if not rows:return
    if any(t.get('scope')!='node' for t in rows):return
    require(len({(t['country'],t['score']) for t in rows})==1,'한 사업 성장 총량은 동일 국가·한 분야여야 함')
    country=rows[0]['country']
    central=bool(slot and slot.get('kind')=='central' and country=='조선')
    previous=choice.get('growth_distribution',{})
    ids=(list(state['countries'][country]['nodes']) if central else
         previous.get('node_ids') or [t['node_id'] for t in rows])
    require(len(ids)==len(set(ids)),'수혜거점 중복')
    choice['growth_targets']=[copy.deepcopy(rows[0])]
    choice['growth_distribution']={'version':4,'method':'equal',
        'coverage':'nationwide' if central or previous.get('coverage')=='nationwide' else 'affected_regions',
        'node_ids':list(ids),'basis':previous.get('basis') or '사업 성장 보상 총량을 고정 수혜거점에 균등 배분. 비용·기간은 사업 전체값.'}

def require(ok,message):
    if not ok:raise ValueError(message)


def validate(state,choice,*,publication=False):
    spec=choice.get('growth_distribution')
    if spec is None:
        require(not (choice.get('total_terms_version')==1 and any(t.get('scope')=='node' for t in choice.get('growth_targets',[]))),'신규 지역 성장 보상의 수혜거점 누락')
        return
    require(isinstance(spec,dict) and set(spec)=={'version','method','coverage','node_ids','basis'},'성장 배분 입력: version/method/coverage/node_ids/basis 필요')
    require(type(spec['version']) is int and spec['version'] in (1,2,3,4) and spec['method']=='equal','성장 총량 배분은 version1/2/3/4·균등 배분만 지원')
    require(spec['coverage'] in ('nationwide','affected_regions') and isinstance(spec['basis'],str) and bool(spec['basis'].strip()),'성장 적용 범위와 배분 근거 필요')
    if spec['version']==4:require(choice.get('total_terms_version')==1,'신규 수혜거점 배분의 총사업 조건 버전 누락')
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

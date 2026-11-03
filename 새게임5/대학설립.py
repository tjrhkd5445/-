"""사용자 지정 대학 묶음: 공통 기반 무보상·학부별 성과·명시한 후불 지급."""
import copy
from decimal import Decimal


def validate(s,c,e):
    u=c.get('project_spec',{}).get('university')
    if not u:return
    e.require(c['mode']=='project' and c['project_spec']['project_type']=='construction','대학은 장기 구축형')
    e.require(u.get('version')==1 and e.text(u.get('authorization')),'대학 구성 명시 승인 필요')
    e.require(not c['growth_targets'] and not c['project_spec'].get('facility_capacity'),'공통 기반 성장·역량 보상 금지')
    e.require(Decimal(str(u['foundation_cash']))>0 and u.get('foundation_reward') is False,'공통 기반 비용·무보상 명시 필요')
    rows=u.get('faculties',[])
    e.require(bool(rows) and len({r['id'] for r in rows})==len(rows),'학부 누락·중복')
    e.require(len({r['facility_capacity']['field_id'] for r in rows})==len(rows),'학부 역량 중복 금지')
    total=Decimal(str(u['foundation_cash']))
    for row in rows:
        total+=Decimal(str(row['cash']))
        e.require(Decimal(str(row['cash']))>0 and e.text(row.get('function')),'학부별 추가 비용·독립 기능 필요')
        item=row['facility_capacity'];fid=item['field_id']
        e.require(item.get('kind')=='facility' and item.get('country')=='조선' and item.get('modifier')==1 and fid in e.LINKS.ALL_FIELDS,'학부 시설 역량은 등록 분야 +1')
        e.require(item['field_name']==e.LINKS.ALL_FIELDS[fid]['name'] and e.text(item['name']),'학부 역량명 불일치')
        e.require(type(row['reward_duration']) is int and row['reward_duration']>0,'학부 자체 보상 기간 필요')
        e.target(s,row['growth_target'])
        e.require(row['growth_target']['scope']=='node','학부 성장 총량은 지역 국정 한 분야')
    e.require(total==e.num(c['project_spec']['cash']['base']),'공통 기반·학부 합계와 총사업비 불일치')
    for k in ('facility_location','facility_scale','facility_technology','facility_operation'):
        e.require(e.text(c['project_spec'].get(k)),'대학 입지·규모·기술·운영 공개 필요')
    payment(s,c,e)


def payment(s,c,e):
    u=c.get('project_spec',{}).get('university')
    if not u:return None
    p=u.get('deferred_payment')
    if p is None:return None
    e.require(e.text(p.get('player_text')) and type(p.get('due')) is int and p['due']==s['quarter_index']+1,'사용자 승인한 다음 분기 후불만 허용')
    e.require((p['due']%4)==1,'세입 정산 분기 후불만 지원')
    return p


def start(s,project,payment,changes,e):
    u=project['choice']['project_spec'].get('university')
    if not u:return
    for row in u['faculties']:
        item=copy.deepcopy(row['facility_capacity']);item['id']=project['id']+':faculty:'+row['id']
        s.setdefault('facility_modifier_reservations',[]).append({'project_id':project['id'],'status':'pending','modifier':item})
    if payment:
        amount=project['paid'];project.update(paid=0,payable=amount)
        s.setdefault('deferred_project_payments',[]).append({'id':project['id']+':payment','project_id':project['id'],'due':payment['due'],'amount':amount,'status':'pending','player_text':payment['player_text']})
        changes.append({'label':'대학 사업비 후불 예약','amount':amount,'due':payment['due']})


def settle(s,e):
    for p in s.get('deferred_project_payments',[]):
        if p['status']!='pending' or p['due']>s['quarter_index']:continue
        amount=e.num(p['amount']);before=e.num(s['cash'])
        e.require(before>=amount,'승인한 대학 후불 사업비 지급 재원 부족·자동 차입 없음')
        s['cash']=before-amount
        project=s['projects'][p['project_id']];project['paid']=e.num(project['paid'])+amount;project['payable']=0
        p.update(status='paid',paid_quarter=s['quarter_index'])
        s['settlements'].append({'id':p['id'],'quarter':s['quarter_index'],'kind':'project_payment','before':before,'after':s['cash'],'summary':'왕립종합대학 사업비 후불 일괄 지급 '+str(amount)})


def faculty_choice(s,c,row,e):
    child=copy.deepcopy(c);child['project_spec'].pop('university')
    child['policy_id']=c['policy_id']+':'+row['id']
    child['growth_targets']=[copy.deepcopy(row['growth_target'])]
    child['reward_duration']=row['reward_duration']
    child['growth_distribution']={'node_ids':list(s['countries']['조선']['nodes']),'coverage':'nationwide','basis':'중앙 전문 학부의 성장 보상 총량을 전국 9지역에 균등 배분'}
    e.dependency('성장보상배분').prepare(child,s,None)
    return child


def growth(s,c,grade,key,changes,deferred,e):
    for row in c['project_spec']['university']['faculties']:
        e.apply_growth(s,faculty_choice(s,c,row,e),grade,key+':faculty:'+row['id'],changes,deferred)

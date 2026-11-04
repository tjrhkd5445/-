"""외국 점수는 10년 경계에서만 갱신. 중간 분기는 적용 기간·보정만 보존한다."""
import copy
import json
from decimal import Decimal, localcontext
from pathlib import Path

RULE=json.loads(Path(__file__).with_name("외국십년정산규칙.json").read_text())


def active(s):
    return s.get('foreign_growth_schedule', {}).get('version') == 1


def activate(s, e):
    e.require(not active(s), '외국 십년 정산 이미 활성화')
    years=[int(x.split(':')[1]) for x in s['settled'] if x.startswith('growth:')]
    first=max(years, default=1835)+1
    legacy={}
    for key in ('growth_accrual','central_growth_accrual'):
        legacy[key]={k:copy.deepcopy(v) for k,v in s[key].items() if json.loads(k)[1]!='조선'}
    s['foreign_growth_schedule']={'version':RULE['version'],'interval_years':RULE['interval_years'],'anchor_year':RULE['anchor_year'],
        'activated_quarter':s['quarter_index'],'first_unsettled_year':first,
        'last_settled_year':first-1,'legacy':legacy,'pending':{}}


def due(s, year):
    p=s['foreign_growth_schedule']
    return year>p['anchor_year'] and (year-p['anchor_year'])%p['interval_years']==0


def record_quarter(s, q, e):
    if not active(s):return
    p=s['foreign_growth_schedule']
    # Load country base rates once per quarter, rather than once per node/field.
    local={c['country']:c['fields'] for c in e.load('외국성장률.json')['countries']}
    central={c['country']:c['fields'] for c in e.load('외국중앙성장률.json')['countries']}
    effects={}
    for effect in s['effects']:
        if effect['country']=='조선' or not effect['start']<=q<effect['end']:continue
        name=effect['country'];scope='central' if effect.get('scope')=='central' else 'node'
        key=e.canonical([scope,effect.get('node_id'),effect['field']])
        bucket=effects.setdefault(name,{})
        prior=bucket.setdefault(key,{'pp':Decimal(0),'sources':[]})
        e.require(effect['source_id'] not in prior['sources'],'동일 외국 성장 효과 중복')
        prior['pp']+=e.num(effect['annual_pp']);prior['sources'].append(effect['source_id'])
    for name,country in s['countries'].items():
        if name=='조선':continue
        if q<country.get('growth_start_quarter',0):continue
        bucket=p['pending'].setdefault(name,{'node_ids':list(country['nodes']),
            'central_fields':list(country['central']),'contexts':[],'quarters':{}})
        e.require(set(bucket['node_ids'])==set(country['nodes']) and set(bucket['central_fields'])==set(country['central']),
                  '외국 십년 정산 중 영토/중앙 분야 변경은 별도 이관 필요')
        e.require(str(q) not in bucket['quarters'],'외국 성장 분기 중복')
        base={'node':{f:str(local[name][f]['annual_rate']) for f in e.LOCAL},'central':{}}
        for f in country['central']:
            if f=='공군' and not country.get('aviation_introduced',False):base['central'][f]='0'
            else:
                e.require(f in central[name],'외국 중앙 성장률 미확정')
                base['central'][f]=str(central[name][f]['annual_rate'])
        if base not in bucket['contexts']:bucket['contexts'].append(base)
        bucket['quarters'][str(q)]={'context':bucket['contexts'].index(base),
            'effects':{key:str(v['pp']) for key,v in effects.get(name,{}).items()}}


def settle(s, year, changes, e):
    """year는 정산 경계 연도. 보관 자료 조회 없이 연도별 복리를 일괄 계산."""
    if not active(s) or not due(s,year):return False
    p=s['foreign_growth_schedule'];end=year-1
    e.require(end>p['last_settled_year'],'외국 십년 성장 중복 정산')
    for name,country in s['countries'].items():
        if name=='조선':continue
        bucket=p['pending'].get(name,{'quarters':{},'contexts':[]})
        first=max(p['first_unsettled_year'],1836+country.get('growth_start_quarter',0)//4)
        if first>end:continue
        for scope,records in [('node',country['nodes']),('central',{None:{'scores':country['central']}})]:
            for ident,node in records.items():
                fields=e.LOCAL if scope=='node' else country['central']
                for field in fields:
                    initial=e.num(node['scores'][field]);value=initial
                    with localcontext() as ctx:
                        ctx.prec=40
                        for y in range(first,end+1):
                            expected=e.growth_expected_quarters(s,name,y,central=scope=='central')
                            if not expected:continue
                            legacy_key='growth_accrual' if scope=='node' else 'central_growth_accrual'
                            token=e.canonical([y,name,ident,field] if scope=='node' else [y,name,field])
                            legacy=p['legacy'][legacy_key].get(token,{'quarters':[],'delta':0})
                            quarters=list(legacy['quarters']);rate_sum=Decimal(0)
                            for q in expected:
                                entry=bucket['quarters'].get(str(q))
                                if entry is None:continue
                                e.require(q not in quarters,'외국 기존 누적/신규 노출 중복')
                                quarters.append(q)
                                base=bucket['contexts'][entry['context']]
                                key=e.canonical([scope,ident,field])
                                rate=e.num(base[scope][field])+e.num(entry['effects'].get(key,0))/100
                                e.require(rate>-1,'외국 연간 -100% 이하 처리 미정')
                                rate_sum+=rate/4
                            e.require(sorted(quarters)==expected,'외국 십년 성장 노출분 누락')
                            value=max(Decimal(0),value+e.num(legacy['delta'])+value*rate_sum)
                    node['scores'][field]=value
                    change={'country':name,'field':field,'before':initial,'after':value,
                            'delta':value-initial,'raw_delta':value-initial,'from_year':first,'through_year':end}
                    if scope=='node':change['node_id']=ident
                    else:change['scope']='central'
                    changes.append(change)
    p.update(last_settled_year=end,first_unsettled_year=year,
             legacy={'growth_accrual':{},'central_growth_accrual':{}},pending={})
    return True

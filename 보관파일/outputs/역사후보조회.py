#!/usr/bin/env python3
"""등록된 해당 분기 역사 후보만 조회. 네트워크·임의 보충·원장 수정 없음."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'규정집'/'이전게임참고'/'실행코드'))
from 게임자료 import RecoveryRequired

REGISTRY=Path(__file__).resolve().parent/'역사사건-1836Q1-1945Q4.json'

def candidates(year,quarter,path=REGISTRY,include_evidence=False,include_annual_review=True):
    if type(year) is not int or type(quarter) is not int or not 1<=quarter<=4:raise ValueError('연도와 분기1~4 필요')
    data=json.loads(Path(path).read_text(encoding='utf-8'))
    record=next((q for q in data['quarters'] if (q['year'],q['quarter'])==(year,quarter)),None)
    if record is None:raise RecoveryRequired('사전등록 범위 밖. 웹으로 자동 보충하지 않음')
    if '미복구' in record['status']:raise RecoveryRequired('과거 분기 자료 미복구. 후보 없음으로 해석하지 않음')
    ids=set(record['event_ids'])
    annual_ids=set(record.get('annual_review_ids',[])) if include_annual_review else set()
    rows=[e for e in data['events'] if e['id'] in ids|annual_ids]
    if {e['id'] for e in rows}!=ids|annual_ids:raise RecoveryRequired('역사 후보 색인 누락. 임의 보충하지 않음')
    for e in rows:
        if e['id'] in ids and (e['year'],e['quarter'])!=(year,quarter):raise RecoveryRequired('역사 후보 분기 불일치')
        if e['id'] in annual_ids and (quarter!=1 or e['year']!=year or e['quarter'] is not None):raise RecoveryRequired('연간 검토 후보 시점 불일치')
    fields=['id','year','quarter','date','date_end','date_precision','calendar','original_date','title','summary','primary_field','priority','topic_key','relevance','adaptation_checks','date_notes','game_use','timing_policy','review_only']
    if include_evidence:fields+=['source','evidence']
    return [{k:e[k] for k in fields if k in e} for e in rows]

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--year',type=int,required=True);p.add_argument('--quarter',type=int,required=True);p.add_argument('--evidence',action='store_true');p.add_argument('--dated-only',action='store_true',help='분기가 미확정인 연간 검토 후보 제외');a=p.parse_args()
    print(json.dumps(candidates(a.year,a.quarter,include_evidence=a.evidence,include_annual_review=not a.dated_only),ensure_ascii=False,indent=2))

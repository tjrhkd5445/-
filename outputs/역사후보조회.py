#!/usr/bin/env python3
"""등록된 해당 분기 역사 후보만 조회. 네트워크·임의 보충·원장 수정 없음."""
import argparse,json
from pathlib import Path
from 게임자료 import RecoveryRequired

REGISTRY=Path(__file__).resolve().parent/'역사사건-1912Q2-1945Q4.json'

def candidates(year,quarter,path=REGISTRY,include_evidence=False):
    if type(year) is not int or type(quarter) is not int or not 1<=quarter<=4:raise ValueError('연도와 분기1~4 필요')
    data=json.loads(Path(path).read_text(encoding='utf-8'))
    record=next((q for q in data['quarters'] if (q['year'],q['quarter'])==(year,quarter)),None)
    if record is None:raise RecoveryRequired('사전등록 범위 밖. 웹으로 자동 보충하지 않음')
    if '미복구' in record['status']:raise RecoveryRequired('과거 분기 자료 미복구. 후보 없음으로 해석하지 않음')
    ids=set(record['event_ids']);rows=[e for e in data['events'] if e['id'] in ids]
    fields=['id','date','date_precision','title','summary','primary_field','priority','topic_key','adaptation_checks','date_notes','game_use']
    if include_evidence:fields+=['source','evidence']
    return [{k:e[k] for k in fields if k in e} for e in rows]

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--year',type=int,required=True);p.add_argument('--quarter',type=int,required=True);p.add_argument('--evidence',action='store_true');a=p.parse_args()
    print(json.dumps(candidates(a.year,a.quarter,include_evidence=a.evidence),ensure_ascii=False,indent=2))

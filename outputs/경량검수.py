#!/usr/bin/env python3
import argparse,json
from pathlib import Path
from 게임자료 import load,ROOT
from 판정지원 import grade
from 보고출력 import validate_result_display

def inspect(root=None,stage='recovery',state=None):
    s=state or load();errors=[]
    if sum(f['score'] for f in s['factions'])!=100:errors.append('현재 정치파벌 합계100 불일치')
    if s['national']['현금']<0:errors.append('현재 복구본에 승인 없는 부채')
    if not 0<=s['reserve']['score']<=5:errors.append('준비금 범위 오류')
    if s['period']['turn']!=246 or s['last_completed_turn']!=246:errors.append('복구 목표턴 변경')
    for p in s['projects']:
        if p['id']=='longer-range-aircraft244-option3-project':
            if (p['paid_cost'],p['duration'],p['due'],p['completion_base_dc'])!=(5,3,'1931년3분기',17):errors.append('신항공기 확정 사업조건 불일치')
            if p['effect_plan'].get('additional_budget'):errors.append('착수 로비보정 완료 재사용 오류')
    for turn,l in s['ledger'].items():
        for j in l['judgments']:
            if j.get('recovery_status')=='결과 확인·주사위 미복구':
                continue
            expected=grade(j['player_final']-j['opponent_final'],opposed=True)
            if j['grade']!=expected:errors.append(j['id']+' 차이/등급 오류')
            if j.get('adopted_choice'):
                effect={'실패':'성공','대실패':'대성공','초실패':'초성공'}.get(j['grade'],j['grade'])
                if j.get('applied_grade')!=effect:errors.append(j['id']+' 채택 효과등급 오류')
            errors+=validate_result_display(j,s)
    political=next(j for j in s['ledger']['turn246']['judgments'] if j['field']=='정')
    moved=[c['after']-c['before'] for c in political['changes'] if c['target'] in ['친소파','친미파']]
    if sorted(moved)!=[-10,10]:errors.append('246턴 고정10점 이전 오류')
    for p in s['portraits']:
        image=p.get('report_thumbnail')
        if image and not (ROOT.parent/image).is_file():errors.append('초상화 파일 없음: '+p['name'])
    return errors

def recovery_warnings(state):return [x['item'] for x in state['recovery']['unresolved']]

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--stage',choices=['recovery','start','options','judgment','rules','royal'],default='recovery');a=p.parse_args();s=load();errors=inspect(stage=a.stage,state=s)
    if errors:print('\n'.join(errors));raise SystemExit(1)
    print('확정 복구값·기계 규칙 검수 통과. 미복구 항목 '+str(len(recovery_warnings(s)))+'건은 원본 확인 필요.')

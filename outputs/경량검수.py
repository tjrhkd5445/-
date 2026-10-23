#!/usr/bin/env python3
import argparse,json
from pathlib import Path
from 게임자료 import load,ROOT
from 판정지원 import grade,war_grade
from 보고출력 import validate_result_display

def inspect(root=None,stage='recovery',state=None,judgments=None):
    s=state or load();errors=[]
    if sum(f['score'] for f in s['factions'])!=100:errors.append('현재 정치파벌 합계100 불일치')
    if any(f['score']<0 for f in s['factions']):errors.append('정치파벌 음수')
    if type(s['national']['현금']) is not int:errors.append('현금은 정수')
    if not 0<=s['reserve']['score']<=5:errors.append('준비금 범위 오류')
    if s['last_completed_turn']>s['period']['turn']:errors.append('완료턴이 현재턴보다 큼')
    from 사건역량 import validate_registry
    try:validate_registry(s)
    except (ValueError,KeyError) as exc:errors.append('자동 역량 원장: '+str(exc))
    rows=judgments or []
    # 복구본 전체 대조는 요청 시만. 게임 중에는 이번 변경 결과만 검사한다.
    if stage=='recovery':rows=[j for l in s['ledger'].values() for j in l['judgments']]
    for j in rows:
        if j.get('recovery_status')=='결과 확인·주사위 미복구':continue
        nonopposed=j.get('interaction_type')=='nonopposed' or j.get('die_sides')==20
        margin=j['player_final']-(j['dc'] if nonopposed else j['opponent_final'])
        expected_grade=war_grade(margin) if j.get('result_rule') in ('war_stage_v1','war_stage_v2') else grade(margin,opposed=not nonopposed)
        if j['grade']!=expected_grade:errors.append(j['id']+' 차이/등급 오류')
        errors+=validate_result_display(j,s)
        for other in j.get('opponents',[]):
            if other['final']!=other['die']+other['bonus_sum']:errors.append(j['id']+' 상대 최종값 오류')
        if j.get('adopted_choice'):
            expected={'실패':'성공','대실패':'대성공','초실패':'초성공'}.get(j['grade'],j['grade'])
            if j.get('capacity_rule_version')==1:expected=j['grade']
            if j.get('applied_grade')!=expected:errors.append(j['id']+' 채택 효과등급 오류')
    if stage=='recovery':
        for p in s['portraits']:
            path=p.get('report_thumbnail')
            if path and not (ROOT.parent/path).is_file():errors.append('초상화 파일 없음: '+p['name'])
    return errors

def recovery_warnings(state):return [x['item'] for x in state['recovery']['unresolved']]

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--stage',choices=['recovery','start','options','judgment','rules','royal'],default='recovery');a=p.parse_args();s=load();errors=inspect(stage=a.stage,state=s)
    if errors:print('\n'.join(errors));raise SystemExit(1)
    print('확정 복구값·기계 규칙 검수 통과. 미복구 항목 '+str(len(recovery_warnings(s)))+'건은 원본 확인 필요.')

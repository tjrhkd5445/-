#!/usr/bin/env python3
"""복구본의 안전한 조회·보고·검수 진입점.

원 18개 파일의 동일 소스 복원 아님. 확인된 공통 계산과 조회/검수는 재구현.
새 턴은 역사 사전자료/완료보상 등 의존자료가 복구되기 전 진행하지 않는다.
"""
import argparse,json
from pathlib import Path
from 게임자료 import load,save,RecoveryRequired
from 보고출력 import render_start,render_results

class TurnProcessor:
    def __init__(self,root=None):self.root=Path(root) if root else Path(__file__).resolve().parent
    def load(self):return load(self.root/'현재 사용 폴더'/'판정기준.json')
    def save(self,state):save(state,self.root/'현재 사용 폴더'/'판정기준.json')
    def report(self,start_report=False,turn=None):
        s=self.load();return render_start(s) if start_report else render_results(s,turn)
    def start(self):
        raise RecoveryRequired('247턴을 아직 시작하지 않았습니다. 역사후보·생산·완료보상 기준은 등록됐으나 원 턴처리 실행부 전체는 미복구입니다. 확정246턴은 보존됩니다.')
    def prepare(self,payload):
        raise RecoveryRequired('새 판정의 원 prepare→compute→commit 실행부 전체는 미복구. 공통 계산 함수만 재구현됐으며 과거 원장 재추첨은 금지합니다.')
    def compute(self):return self.prepare(None)
    def commit(self,payload):return self.prepare(payload)

def main():
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['status','start','report','validate','prepare','compute','commit']);p.add_argument('--root');p.add_argument('--start-report',action='store_true');p.add_argument('--turn',type=int);p.add_argument('--input');a=p.parse_args();t=TurnProcessor(a.root)
    try:
        if a.mode=='report':print(t.report(a.start_report,a.turn))
        elif a.mode=='status':
            s=t.load();print(json.dumps({'period':s['period'],'recovery':s['recovery']['kind'],'unresolved':[x['id'] for x in s['recovery']['unresolved']]},ensure_ascii=False))
        elif a.mode=='validate':
            from 경량검수 import inspect
            errors=inspect(state=t.load());print('통과' if not errors else '\n'.join(errors));raise SystemExit(bool(errors))
        else:
            value=getattr(t,a.mode)(json.loads(Path(a.input).read_text()) if a.input else {}) if a.mode in ['prepare','commit'] else getattr(t,a.mode)();print(value)
    except (ValueError,RecoveryRequired) as e:print(str(e));raise SystemExit(2)

if __name__=='__main__':main()

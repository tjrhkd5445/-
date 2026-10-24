#!/usr/bin/env python3
"""어느 체크아웃 경로에서도 게임을 진행하지 않고 재개 준비만 확인한다."""
import argparse,hashlib,json,sys
from pathlib import Path

REPO=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(REPO/'outputs'))

def check(verify_backup=False):
    from 게임자료 import load,digest
    from 경량검수 import inspect
    from 보고출력 import render_results,render_start,automatic_reports
    source=REPO/'outputs/현재 사용 폴더/판정기준.json';before=source.read_bytes();state=load(source)
    if not state.get('rules',{}).get('common_turn_engine'):raise ValueError('현행 실행부 원장 없음·백업 브랜치를 선택하세요')
    turn=state['period']['turn'];ledger=state['ledger'].get(f'turn{turn}',{})
    errors=inspect(stage='judgment',state=state,judgments=ledger.get('judgments',[]))
    for kind,label in [('fighter','전투기'),('bomber','폭격기')]:
        models=state.get('aircraft_operations',{}).get('models',{}).get(kind)
        if models and sum(row['count'] for row in models.values())!=state['military_inventory_report']['aircraft'][label]:errors.append(label+' 신구기종 합계 불일치')
    missing=[p['name'] for p in state['portraits'] if not p.get('report_thumbnail')]
    for p in state['portraits']:
        if p.get('report_thumbnail') and not (REPO/p['report_thumbnail']).is_file():errors.append(p['name']+' 등록 초상화 파일 없음')
    before_object=digest(state)
    if ledger.get('judgments'):render_results(state,turn=turn)
    if state.get('current_events'):
        completed,periodic=automatic_reports(ledger.get('automatic',[]));render_start(state,completed,periodic)
    if digest(state)!=before_object or source.read_bytes()!=before:errors.append('재개 확인 중 원장 변경')
    checkpoint=json.loads((REPO/'재개설정.json').read_text())
    if verify_backup:
        for name,expected in checkpoint['checkpoint']['sha256'].items():
            path=Path(name)
            if path.name=='왕실.md' or path.is_absolute() or '..' in path.parts:raise ValueError('금지된 검증 경로')
            actual=hashlib.sha256((REPO/path).read_bytes()).hexdigest()
            if actual!=expected:errors.append('백업 파일 불일치: '+name)
    if errors:raise ValueError(' / '.join(errors))
    pending=state.get('runtime',{})
    step='commit' if pending.get('preview') else 'compute' if pending.get('pending') else 'prepare_actions' if state.get('current_events') else 'start' if state['last_completed_turn']==turn else 'prepare_events'
    return {'상태':'재개 준비 완료','현재턴':turn,'연도':state['period']['year'],'분기':state['period']['quarter'],'완료턴':state['last_completed_turn'],'다음작업':step,'자동진행':False,'현금':state['national']['현금'],'비상준비금':state['reserve']['score'],'예약사건':[{'turn':e.get('turn'),'title':e.get('title')} for e in state.get('scheduled_events',[])],'초상화첨부대기':missing,'백업검증':'통과' if verify_backup else '생략(게임 진행 후에는 일반 확인 사용)'}

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--verify-backup',action='store_true');args=parser.parse_args()
    try:print(json.dumps(check(args.verify_backup),ensure_ascii=False,indent=2))
    except (ValueError,FileNotFoundError) as error:print('재개 확인 실패: '+str(error),file=sys.stderr);return 1
    return 0

if __name__=='__main__':raise SystemExit(main())

from 상시생산 import project_view
#!/usr/bin/env python3
"""점수표·보정치의 실제 변경분만 저장. 왕실.md는 읽기·쓰기 금지."""
import argparse
from 게임자료 import load,ROOT,known

def render_scoreboard(s):
    m=s['military_inventory_report'];a=m['army'];marine=m['marines']
    lines=['# 점수표 — '+str(s['period']['turn'])+('턴 진행 중' if s['period']['turn']>s['last_completed_turn'] else '턴 완료'),'','외국 국정·전차·함선·사단정원·편제단위는 사용자 승인 추정값입니다. 국내 국정·현재 자원·항공기 보유량은 기존 확인값을 유지합니다.','','## 대한제국 국정표','','| 항목 | 현재 |','|---|---:|']
    for field in ['현금','황권','외교','민심','농림수산','산업·상업','육군','기술','해군','교육','공군']:lines.append(f"| {field} | {s['national'][field]} |")
    lines+=['',f"비상준비금: **{s['reserve']['score']}**",'','## 정치세력','','| 파벌 | 세력 |','|---|---:|']
    lines +=[f"| {f['name']} | {f['score']} |" for f in s['factions']]
    lines+=['','이해집단 점수는 사용하지 않습니다.','','## 외국 국정 — 승인 추정','','| 국가 | 농림수산 | 산업·상업 | 기술 | 교육 | 육군 | 해군 | 공군 |','|---|---:|---:|---:|---:|---:|---:|---:|']
    fields=['농림수산','산업·상업','기술','교육','육군','해군','공군']
    for f in s['foreign']:lines.append('| '+f['country']+' | '+' | '.join(str(f['scores'][k]) for k in fields)+' |')
    lines+=['','### 외교·국가 상태','','| 국가 | 황권 | 외교 | 민심 | 대조선 태도 |','|---|---:|---:|---:|---:|']
    for f in s['foreign']:lines.append('| '+f['country']+' | '+' | '.join(str(f['scores'][k]) for k in ['황권','외교','민심'])+f" | {f['attitude']} |")
    lines+=['','외국 소수잔여는1931년2분기 복구 기준일에0으로 설정했습니다.','','## 육군 상비·예비 편제 — 승인 추정','','| 구분 | 사단 | 병력 | 상태 |','|---|---:|---:|---|',f"| 정예 상비보병 | {a['active_divisions']}개 | {a['standing_personnel']:,}명 | 사단당 {a['active_division_strength']:,}명 |",f"| 정예 예비보병 | {a['reserve_divisions']}개 | 동원정원 {a['reserve_mobilization_personnel']:,}명 | 사단당 {a['reserve_division_strength']:,}명·전원 상근 아님 |",'','### 전차','','| 구분 | 편제 | 수량 | 상태 |','|---|---|---:|---|']
    t=m['formations']['tank'];lines.append(f"| 표준전차 | {m['formation_units']['tank']}대 기준 전차대대 {t['units']}개 | {m['ground_equipment']['표준전차']}대 | 승인 추정·잉여 {t['unassigned_equipment']}대 |")
    lines+=['','전차부대·지원병과 인원은 보병정원에 임의 합산하지 않습니다.','','## 해병 — 승인 추정','','| 구분 | 사단 | 병력 | 상태 |','|---|---:|---:|---|',f"| 경량 정예 해병 | {marine['divisions']}개 | {marine['personnel']:,}명 | 사단당 {marine['division_strength']:,}명 |",'','## 해군 편제 — 승인 추정','','기존3개 함대 체제를 유지하며 전선별·함대별 배속은 자동 변경하지 않습니다.','','| 함종 | 보유 | 246턴 인수분(보유에 포함) |','|---|---:|---:|']
    for name,key in [('경비정','patrol_boats'),('구축함','destroyers'),('순양함','cruisers'),('장갑순양함','armored_cruisers'),('전함','battleships')]:lines.append(f"| {name} | {m['navy']['holdings'][key]}척 | {m['last_deliveries'].get(name,0)}척 |")
    lines+=['','## 공군 편제','','보유량은 확인값, 작전편제 단위는 승인 기준입니다.','','| 기종 | 보유 | 작전편제 | 잉여 |','|---|---:|---|---:|']
    for name,key in [('전투기','fighter'),('폭격기','bomber')]:
        f=m['formations'][key];lines.append(f"| {name} | {m['aircraft'][name]}대 | {m['formation_units'][key]}대 기준 {f['unit']} {f['units']}개 | {f['unassigned_equipment']}대 |")
    lines.append(f"| 훈련기 | {m['aircraft']['훈련기']}대 | 사관학교 교육용·전투편제 제외 | — |")
    for kind,label in [('fighter','전투기'),('bomber','폭격기')]:
        models=s.get('aircraft_operations',{}).get('models',{}).get(kind)
        if models:lines.append(label+': '+' · '.join(('신기종' if name=='new' else '이전 기종')+f" {profile['count']}대·행동반경 {profile['radius_km']}km" for name,profile in models.items())+'.')
    lines+=['','## 장기프로젝트','','| 사업 | 상태 | 다음 검증·정산 |','|---|---|---|']
    for p in (project_view(s,x) for x in s['projects']):lines.append(f"| {p['name']} | {p.get('phase',p['status'])} | {p.get('due') or p.get('annual_cycle',{}).get('next_settlement')} |")
    lines+=['','## 민간대표 중앙 지지파벌','','| 인물 | 직책 | 파벌 |','|---|---|---|']
    for p in s['portraits']:
        if p['name'] in ['정기은','권세린','오해린']:lines.append(f"| {p['name']} | {p['office']} | {p['faction']}·승인 추정 |")
    lines+=['','현재 점수의 소수 잔여는246턴 종료 시점에0으로 초기화했습니다. 이후 기존 감쇠·잔여 누적을 적용합니다.']
    return '\n'.join(lines)+'\n'

def render_modifiers(s):
    if s.get('capacity_registry'):
        lines=['# 보정치 — 자동 적용 역량','','긍정/부정 각각: 0개0 · 1~3개1 · 4~6개2 · 7~10개3 · 11~15개4 · 16개 이상5. 최종값=긍정−부정. 개별·사건 합계 −5~+5.','','새 사건은 유형 대응표로 자동 적용. 기존 explicit_bonuses는 공개된 사건·장기사업 호환 스냅샷이며 중복 가산하지 않습니다.','','| 역량 | 긍정 구성 | 부정 구성 | 최종 보정 |','|---|---:|---:|---:|']
        for b in s['capacity_registry']:
            lines.append(f"| {b['keyword']} | {b['component_count']} | {b['negative_component_count']} | {b['bonus']:+} |")
        for b in s['capacity_registry']:
            lines+=['','## '+b['keyword'],'']+['- 긍정: '+c for c in b['components']]+['- 부정: '+c for c in b['negative_components']]
        lines+=['','## 별도 조건부 항목','']
        for b in s.get('capacity_conditionals',[]):
            lines+=['### '+b['keyword'],'',b['scope']]+['- '+c for c in b['components']]
        return '\n'.join(lines)+'\n'
    compression=s['rules']['capacity_bonus_system']['compression']
    bands=' / '.join(f'{band}개 +{value}' for band,value in compression['component_bands'].items())+'.'
    lines=['# 보정치 — 역량별 구성·점수','','현존 복구 목록을 바탕으로 사용자 승인한 새 분류입니다. 과거 전체 목록의 완전 복원은 아닙니다. 확정된 과거 판정 결과는 소급 변경하지 않습니다.','',bands,'',f'개별 역량 상한 +{compression["individual_cap"]}, 판정당 명시 역량 합계 상한 +{compression["event_cap"]}. 국정·파벌·황권은 별도입니다. 한 보정치는 한 역량에만 편입하고 삭제·옛 명칭·통폐합 하위명·조약 조항은 중복 집계하지 않습니다. 구성 변경 시에만 점수를 갱신하며 평소에는 명시한 역량의 저장점수만 조회합니다.','','| 역량 | 보정치 수 | 보정 |','|---|---:|---:|']
    for b in s['explicit_bonuses']:lines.append(f"| {b['keyword']} | {b['component_count']} | +{b['bonus']} |")
    for b in s['explicit_bonuses']:
        lines+=['','## '+b['keyword'], '']+['- '+c for c in b['components']]
    for b in s['explicit_bonuses']:
        if b.get('kind')=='campaign_preparation':
            lines+=['','### 적용 제한','',b['scope'],'','| 준비성과 | 적용처 | 제한 |','|---|---|---|']
            lines += ['| '+ ' | '.join(row)+' |' for row in b['application_rows']]
            lines += ['', '사용 완료: '+(' · '.join(b.get('used',[])) or '없음'), '활성: '+('예' if b.get('active') else '아니오')]
    lines+=['','## 집계 제외된 통폐합 하위명','']
    for old,new in s['rules']['capacity_bonus_system'].get('component_aliases',{}).items():lines.append(f'- {old} → {new}에 포함·별도 집계하지 않음')
    lines+=['','## 활성 부정보정','']+['- '+b['keyword'] for b in s['negative_bonuses'] if b.get('active')]
    return '\n'.join(lines)+'\n'

def render_royal(s):
    lines=['# 왕실','','황실 고유·육성 사건은 중단합니다. 아래 직무와 관련된 일반 사건에 참여합니다. 과거 경험의 정확한 수치는 미복구이며 임의 평가하지 않습니다.','','| 인물 | 생년 | 직위·파벌 | 담당 직무 |','|---|---|---|---|']
    for name,born,title,office in [('홍예진','미확인','황후','노동생활정책위원장'),('이명희','1894년4분기','황녀','사회복지위원장'),('이명서','1897년4분기','황녀','문화예술위원장')]:lines.append(f'| {name} | {born} | {title}·친미파 | {office} |')
    lines+=['','국무회의 산하에서 정책 제안·조정·보고·승인사업 책임을 수행합니다. 담당 부처의 집행권과 예산 절차는 유지하며 군 지휘권이나 자동 보정은 없습니다.','','초상화는 사용자 첨부 대기입니다. 새 이미지를 생성하거나 다른 그림으로 대체하지 않았습니다.']
    lines+=['','## 과거 역량 표의 복구 상태','','과거에는 국정분야 경험1회 입문·2회 숙련·3회 전문으로 평가하는 최종 규정이 적용됐습니다. 지금은 새 개인 경험을 지급하지 않습니다. 당시 개인별 누적 경험과 초기평가 하한이 없어 단계를 재추정하지 않습니다.']
    for name in ['홍예진','이명희','이명서']:
        lines+=['','### '+name,'','| 항목 | 현재 상태 | 활용 |','|---|---|---|']
        for field in ['황실관계(황권)','외교','민심','농림수산','산업·상업','교육','기술','육군','해군','공군']:
            lines.append('| '+field+' | 과거 경험·단계 미복구 | 임명 직무·일반 사건의 실제 관련성으로 참여 검토 |')
    return '\n'.join(lines)+'\n'

RENDERERS={'점수표.md':render_scoreboard,'보정치.md':render_modifiers}

def export(state,documents=None,root=None):
    documents=list(RENDERERS) if documents is None else list(documents)
    for name in documents:
        if name=='왕실.md':raise PermissionError('사용자 지시: 왕실.md 읽기·쓰기 금지')
        if name not in RENDERERS:raise ValueError('자동 수정 대상 문서 아님: '+name)
    changed=[]
    for name in documents:
        path=(ROOT if root is None else __import__('pathlib').Path(root))/'현재 사용 폴더'/name;text=RENDERERS[name](state)
        if not path.exists() or path.read_text()!=text:path.write_text(text);changed.append(name)
    return changed

def write_changed(state,documents=None):return export(state,documents)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--documents',nargs='+');a=p.parse_args();print('변경 문서: '+', '.join(export(load(),a.documents)))

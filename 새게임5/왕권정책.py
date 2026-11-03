"""왕권은 요청형 보정 전용. 신규 공개본에 규칙을 고정하고 과거 판정을 보존한다."""
import copy
import json
from pathlib import Path
RULE = json.loads(Path(__file__).with_name('왕권규칙.json').read_text())


def publication(event):
    out = copy.deepcopy(event)
    # 입력자가 구형/축소 스냅샷을 주입할 수 없다.
    out['royal_outcome_rule'] = copy.deepcopy(RULE)
    bases = [c.get('basis', {}) for c in out.get('choices', [])]
    if out.get('opponent'): bases.append(out['opponent'].get('basis', {}))
    if any('왕권' in b.get('fields', []) for b in bases):
        raise ValueError('왕권은 요청형 왕권보정 전용·신규 관련 국정 입력 금지')
    def check(value):
        if isinstance(value, dict):
            if value.get('field') == '왕권' or value.get('score') == '왕권':
                raise ValueError('신규 왕권 성장/직접 보상 금지·공통 판정 결과만 적용')
            for child in value.values(): check(child)
        elif isinstance(value, list):
            for child in value: check(child)
    for choice in out.get('choices', []):
        check(choice.get('growth_targets', []))
        check(choice.get('effects_by_grade', {}))
        check(choice.get('project_spec', {}).get('completion_effects_by_grade', {}))
    return out


def activate(state, e):
    def action(s):
        e.require(not s.get('royal_policy_version'), '왕권 정책 이미 적용됨')
        stopped=[]
        for effect in s['effects']:
            if effect.get('scope')=='central' and effect.get('country')=='조선' and effect.get('field')=='왕권' and effect['end']>s['quarter_index']:
                stopped.append(copy.deepcopy(effect))
                effect['end']=max(effect['start'], s['quarter_index'])
        pending=[]
        for token, entry in s.get('central_growth_accrual', {}).items():
            key=json.loads(token)
            if key[1:]==['조선','왕권'] and key[0]>=1836+s['quarter_index']//4:
                pending.append({'token':token,'delta':entry['delta']})
                entry['delta']=e.Decimal(0)
        s['royal_policy_version']=RULE['version']
        s['royal_policy_activation']={'quarter':s['quarter_index'],'stopped_effects':stopped,'stopped_pending':pending,'score_preserved':s['countries']['조선']['central']['왕권']}
    return e.atomic(state,'activate-royal-policy',action)

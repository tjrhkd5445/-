"""현금 확보 보상을 공개 시점의 지역 세원으로 계산한다. 지급·추첨 없음."""
import copy
import json
from decimal import Decimal, ROUND_DOWN, localcontext
from pathlib import Path

RULE = json.loads(Path(__file__).with_name('현금보상규칙.json').read_text())


def prepare(state, event, api, *, replace=False):
    out = copy.deepcopy(event)
    slot = next((s for s in state.get('schedule', []) if s['id'] == out.get('slot_id')), {})
    if slot.get('choice_opportunity_version', 0) < 2 and not replace:
        return out
    for choice in out.get('choices', []):
        if choice.get('effect_review', {}).get('primary') != 'cash':
            continue
        if choice.get('cash_reward') and not replace:
            continue
        if out.get('status') and not replace:
            continue
        country = choice['basis']['country']
        if country != '조선' or not state.get('population_calculation'):
            raise ValueError('현금 보상은 인구·징세 기준이 있는 조선만 지원')
        nodes = state['countries'][country]['nodes']
        node_id = slot.get('node_id')
        selected = [node_id] if node_id is not None else list(nodes)
        profile = choice.get('cost_profile')
        if choice['mode'] == 'project':
            raise ValueError('현금 주효과 장기사업은 별도 보상 규칙 확정 필요')
        if profile not in RULE['cost_multipliers']:
            raise ValueError('현금 보상에는 즉시형 비용 유형 필요')
        population = api.dependency('인구계산')
        with localcontext() as ctx:
            ctx.prec = 40
            total = Decimal(0)
            snapshot = []
            for ident in selected:
                node = nodes[ident]; scores = node['scores']; p = population.parameters(state, ident)
                collection = min(p['collection_cap'], p['collection_base'] + p['collection_administration'] * Decimal(str(scores['행정'])) + p['collection_finance'] * Decimal(str(scores['재정'])))
                base = sum((p[coef] * Decimal(str(scores[field])) for coef, field in [('tax_agriculture', '농림수산'), ('tax_industry', '산업'), ('tax_commerce', '상업')]), Decimal(0))
                value = Decimal(str(node['population'])) / 1000000 * base * collection
                total += value
                snapshot.append({'node_id': ident, 'population': node['population'], 'scores': {f: scores[f] for f in ('행정', '재정', '농림수산', '산업', '상업')}, 'annual_tax_base': str(value)})
            amounts = {g: str((total * Decimal(RULE['base_rate']) * Decimal(RULE['cost_multipliers'][profile]) * Decimal(m)).quantize(Decimal('0.01'), rounding=ROUND_DOWN)) for g, m in RULE['grade_multipliers'].items()}
        table = choice['effects_by_grade']
        for grade, rows in table.items():
            # 명시된 실패 비용은 보존하고 임의 양수 현금 보상만 대체한다.
            table[grade] = [r for r in rows if r.get('kind') != 'cash' or Decimal(str(r['delta'])) <= 0]
            if grade in amounts and Decimal(amounts[grade]) > 0:
                table[grade].append({'kind': 'cash', 'delta': amounts[grade], 'reason': choice['effect_review']['cash_source']})
        choice['cash_reward'] = {'version': RULE['version'], 'quarter': state['quarter_index'], 'annual_tax_base': str(total), 'cost_multiplier': RULE['cost_multipliers'][profile], 'amounts': amounts, 'nodes': snapshot}
    return out


def migrate(state, event_ids, player_text, api):
    if not player_text.strip() or not event_ids:
        raise ValueError('현재 미판정 사건의 명시 이관 요청 필요')
    def action(s):
        for ident in event_ids:
            old = s['events'][ident]
            if old.get('status') != 'published' or old['quarter'] != s['quarter_index']:
                raise ValueError('현재 미판정 사건만 현금 보상 이관 가능')
            if not all(c.get('effect_review', {}).get('primary') == 'cash' for c in old['choices']):
                raise ValueError('현금 주효과 사건만 이관 가능')
            updated = prepare(s, old, api, replace=True)
            for choice in updated['choices']:
                choice['disclosure'] = api.disclose_choice(s, choice)
            updated['disclosure_hash'] = api.digest({k: v for k, v in updated.items() if k not in ('status', 'disclosure_hash')})
            s.setdefault('cash_reward_migrations', []).append({'event_id': ident, 'quarter': s['quarter_index'], 'player_text': player_text, 'previous': copy.deepcopy(old)})
            s['events'][ident] = updated
    return api.atomic(state, 'migrate-cash-reward', action)

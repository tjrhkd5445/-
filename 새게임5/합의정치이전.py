"""합의된 정치 자유행동의 실제 집행 성과: 총량 1회 추첨·복수 파벌 분담."""
from decimal import Decimal, ROUND_DOWN

COST = {'무료운영': '0.75', '표준유료': '1', '성과확대형': '1.25', '성과집중형': '1.5'}


def validate(state, event, api):
    spec = event.get('agreed_political_transfer')
    if spec is None:
        return
    api.require(spec.get('version') in (1, 2) and event.get('free_action') is True and event['type'] == 'policy_competition' and not event.get('opponent'), '합의 이전은 상대 없는 정치 자유행동만 지원')
    api.require(len(event['choices']) == 1, '합의 이전은 완성된 단일안 필요')
    choice = event['choices'][0]
    api.require(choice['number'] == 1 and choice['mode'] == 'immediate' and choice['effect_review']['primary'] == 'political_influence' and not choice['growth_targets'], '합의 이전은 즉시형 정치 영향력 단독 효과')
    api.require(choice.get('cost_profile') in COST, '합의 이전의 비용 유형 필요')
    receiver = spec['receiver']; donors = spec['donors']
    api.require(receiver == state['people'][choice['proposer_id']]['faction'] and receiver in state['factions'], '수혜 파벌은 대표의 현재 파벌')
    distribution = api.dependency('파벌이전')
    shares = distribution.weights(donors)
    if spec['version'] == 1:
        api.require(isinstance(donors, list) and len(donors) == 2, '구형 합의 이전은 두 파벌 반분 유지')
    distribution.allocate(state['factions'], receiver, donors, 0)
    api.require(all(api.text(spec.get(k)) for k in ('agreement', 'transfer_basis', 'player_text')), '합의·이전 근거·사용자 지시 필요')
    api.require(not event.get('faction_transfer') and not any(choice['effects_by_grade'].values()), '합의 이전과 다른 직접·기본 이전 중복 금지')
    choice.setdefault('agreed_political_reward', {'version': spec['version'], 'cost_multiplier': COST[choice['cost_profile']], 'receiver': receiver, 'donors': list(shares), 'weights': {d: str(w) for d, w in shares.items()}})


def apply(state, event, choice, grade, changes, api):
    spec = event.get('agreed_political_transfer')
    if spec is None or grade not in api.SUCCESS:
        return
    validate(state, event, api)
    sides = {'성공': 1, '대성공': 2, '초성공': 3}[grade]
    total = Decimal(api.roll(state, event['id'] + ':agreed-faction', sides)) * 2 * Decimal(choice['agreed_political_reward']['cost_multiplier'])
    reward = choice['agreed_political_reward']
    receiver = reward['receiver']
    # 기공개 version1은 저장된 두 파벌 반분, 신규 version2는 임의 개수·가중치.
    donors = reward.get('weights', reward['donors'])
    allocation = api.dependency('파벌이전').allocate(state['factions'], receiver, donors, total)
    for donor, amount in allocation['amounts'].items():
        before = {f: api.num(state['factions'][f]) for f in (donor, receiver)}
        state['factions'][donor] = before[donor] - amount
        state['factions'][receiver] = before[receiver] + amount
        changes.append({'label': '합의 정치 영향력 이전', 'from': donor, 'to': receiver, 'amount': amount, 'faction_before': before, 'faction_after': {f: state['factions'][f] for f in before}})


def distribution_description(reward):
    donors = reward['donors']
    weights = reward.get('weights', dict.fromkeys(donors, '1'))
    if len(set(Decimal(str(w)) for w in weights.values())) == 1:
        method = '각각 절반' if len(donors) == 2 else '균등'
        return '·'.join(donors) + '가 ' + method + ' 부담'
    return ' / '.join(d + ' 가중치 ' + str(weights[d]) for d in donors) + ' 비례 부담'


def disclosure(choice):
    reward = choice['agreed_political_reward']
    grades = [grade_description(choice, g).split(' 중 1회 추첨')[0] for g in ('성공','대성공','초성공')]
    return ' / '.join(g + ' ' + text for g, text in zip(('성공','대성공','초성공'), grades)) + ' · 총량 한 번 추첨 후 ' + distribution_description(reward) + '(각 보유량 한도·부족분 재분배 없음). 실패계열 이전 0·합의는 유지.'


def grade_description(choice, grade):
    reward = choice['agreed_political_reward']
    if grade not in ('성공', '대성공', '초성공'):
        return '정치 영향력 이전 0·합의와 재심권 유지'
    sides = {'성공': 1, '대성공': 2, '초성공': 3}[grade]
    factor = Decimal(reward['cost_multiplier'])
    amounts = [str((Decimal(n) * 2 * factor).quantize(Decimal('.01'), rounding=ROUND_DOWN)) for n in range(1, sides + 1)]
    return reward['receiver'] + ' 총 +' + ' 또는 +'.join(amounts) + ' 중 1회 추첨 · ' + distribution_description(reward) + '(보유량 한도)'

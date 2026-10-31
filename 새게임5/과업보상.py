"""신규 공개 선택지의 성장 보상 배율을 고정한다. 원장·난수는 변경하지 않는다."""
import json
from decimal import Decimal, localcontext
from pathlib import Path

RULE = json.loads(Path(__file__).with_name('과업보상규칙.json').read_text())


def attach(choice, judgment_rule):
    try:
        spec = choice['requirement']
        with localcontext() as ctx:
            ctx.prec = 40
            task = Decimal(str(judgment_rule['task_levels'][str(spec['level'])])) / Decimal(RULE['task_normalizer'])
            scale = Decimal(str(judgment_rule['scale_factors'][spec['scale']]))
            value = task * scale
    except (KeyError, TypeError):
        raise ValueError('과업 보상 산정에 유효한 요구 수준·규모 필요') from None
    choice['task_reward'] = {'version': RULE['version'], 'level': spec['level'],
        'scale': spec['scale'], 'task_factor': str(task), 'scale_factor': str(scale),
        'multiplier': str(value)}


def multiplier(choice):
    profile = choice.get('task_reward')
    if profile is None:
        return Decimal(1)  # 기공개 사건·진행사업의 기존 보상 보존
    if profile['version'] != 1:
        raise ValueError('지원하지 않는 과업 보상 버전')
    task, scale, value = (Decimal(profile[k]) for k in ('task_factor', 'scale_factor', 'multiplier'))
    with localcontext() as ctx:
        ctx.prec = 40
        if not all(v.is_finite() and v > 0 for v in (task, scale, value)) or task * scale != value:
            raise ValueError('과업 보상 배율 스냅샷 오류')
    return value

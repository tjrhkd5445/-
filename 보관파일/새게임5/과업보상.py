"""신규 공개 선택지의 성장 보상 배율을 고정한다. 원장·난수는 변경하지 않는다."""
import json
from decimal import Decimal, localcontext
from pathlib import Path

RULE = json.loads(Path(__file__).with_name('과업보상규칙.json').read_text())


def attach(choice, judgment_rule):
    if judgment_rule['version'] == 'integrated-v2':
        spec = choice.get('requirement', {})
        name = spec.get('difficulty')
        if name not in judgment_rule['difficulty']:
            raise ValueError('통합 요구 수준의 7단계 난이도 필요')
        choice['task_reward'] = {'version': 3, 'difficulty': name,
            'multiplier': RULE['integrated_growth_reward']['multiplier']}
        return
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
    if profile['version'] == 3:
        if profile.get('multiplier') != '1':raise ValueError('난이도 성장 배율 제거 후 배율은1이어야 함')
        return Decimal(1)
    if profile['version'] == 2:
        table = json.loads(Path(__file__).with_name('통합판정규칙.json').read_text())['difficulty']
        name = profile.get('difficulty')
        if name not in table or profile.get('multiplier') != table[name]['reward']:
            raise ValueError('통합 난이도 보상 스냅샷 오류')
        return Decimal(profile['multiplier'])
    if profile['version'] != 1:
        raise ValueError('지원하지 않는 과업 보상 버전')
    task, scale, value = (Decimal(profile[k]) for k in ('task_factor', 'scale_factor', 'multiplier'))
    with localcontext() as ctx:
        ctx.prec = 40
        if not all(v.is_finite() and v > 0 for v in (task, scale, value)) or task * scale != value:
            raise ValueError('과업 보상 배율 스냅샷 오류')
    return value


def remove_difficulty_rewards(state,payload,engine):
    """사용자 명시 이관: 미판정·미완료의 미래 성장만 변경한다."""
    if not isinstance(payload,dict) or not payload.get('player_text','').strip():
        raise ValueError('난이도 성장 배율 제거 사용자 원문 필요')
    def action(s):
        changes=[]
        def migrate(choice,owner):
            previous=choice.get('task_reward')
            if not previous or previous['version']!=2:return
            multiplier(choice)
            choice['task_reward']={'version':3,'difficulty':previous['difficulty'],'multiplier':'1'}
            choice['disclosure']=engine.disclose_choice(s,choice)
            changes.append({'owner':owner,'policy_id':choice['policy_id'],'before':previous,'after':dict(choice['task_reward'])})
        for event in s.get('events',{}).values():
            if event['status']=='resolved':continue
            for choice in event['choices']:migrate(choice,event['id'])
            event['disclosure_hash']=engine.digest({k:v for k,v in event.items() if k not in ('status','disclosure_hash')})
        for draft in s.get('event_drafts',[]):
            for choice in draft.get('choices',[]):migrate(choice,draft['id'])
            for choice in draft.get('raw_input',{}).get('choices',[]):
                if choice.get('task_reward',{}).get('version')==2:
                    choice['task_reward']={'version':3,'difficulty':choice['task_reward']['difficulty'],'multiplier':'1'}
        for project in s.get('projects',{}).values():
            if project['status'] in ('active','delayed','awaiting_start'):migrate(project['choice'],project['id'])
        s.setdefault('reward_policy_migrations',[]).append({'quarter':s['quarter_index'],'player_text':payload['player_text'],'changes':changes,'past_effects_unchanged':True})
    return engine.atomic(state,'remove-difficulty-growth',action)

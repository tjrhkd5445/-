"""규칙·명령·의존값이 바뀌면 과거 계산을 재사용하지 않는다."""
from 게임자료 import digest

def signature(state,payload):
    return digest({'rules':state['rules'],'period':state['period'],'national':state['national'],'factions':state['factions'],'foreign':state['foreign'],'bonuses':state['explicit_bonuses'],'payload':payload})

def matches(state,payload,stored):return stored.get('signature')==signature(state,payload)

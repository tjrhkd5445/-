"""일상 게임 원장과 분리한246턴 시험 기준. 실제 파일을 덮어쓰지 않는다."""
import copy,json
from pathlib import Path
from 게임자료 import load

def baseline_state():
    state=load();patch=json.loads((Path(__file__).parent/'fixtures/turn246-baseline.json').read_text())
    for key in ('period','national','factions','foreign','reserve','military_inventory_report','cash_system','annual_context'):state[key]=copy.deepcopy(patch[key])
    state.update(last_completed_turn=246,active_ledger_turn=246,current_events=[],scheduled_events=[],next_turn_directives=[])
    state.pop('runtime',None)
    state['production'].update(next_settlement='1932년2분기',paid=True,cycle_start='1931년2분기',fractional_progress={k:'0' for k in state['production']['fractional_progress']})
    state['ledger']={k:v for k,v in state['ledger'].items() if int(k[4:])<=246}
    for table in (state['score_change_carry']['national'],*state['score_change_carry']['foreign_national'].values(),state['score_change_carry'].get('foreign_attitude',{})):
        for key in table:table[key]=0
    p=copy.deepcopy(patch['aircraft_project'])
    p['effect_plan']['state_updates']=[{'path':'aircraft_operations.verified_new_model_capabilities','value':{'fighter_radius_km':300,'bomber_radius_km':500,'domestic_trial_production_rights':True,'existing_aircraft_retrofit':False}}]
    state['projects']=[p for p in state['projects'] if p.get('project_type') in ('recurring_production','recurring_training')]+[p]
    from 사업보정재사용 import remember
    for project in state['projects']:
        if project.get('saved_bonus_assessment'):remember(state,project,project['saved_bonus_assessment'])
    return state

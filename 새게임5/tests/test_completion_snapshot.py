import sys as _legacy_sys
from pathlib import Path as _LegacyPath
_legacy_sys.path.insert(0,str(_LegacyPath(__file__).resolve().parents[2]/'tests'))
import legacy_relative_fixture as legacy_fixture
import sys
sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2]/'tests'))
import isolated_game_fixtures as isolated
import copy
import importlib.util
import json
from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]
def engine():
 sp=importlib.util.spec_from_file_location('snapshot_engine',ROOT/'표준운영.py');m=importlib.util.module_from_spec(sp);sp.loader.exec_module(m);return legacy_fixture.install_v1(m)
class CompletionSnapshotTests(unittest.TestCase):
 def test_only_applied_capacities_are_frozen(self):
  m=engine();b={'source_field_id':16,'parts':{'조선 산업':9,'왕권파':3,'왕권보정':1,'추가예산':2,'안동김씨파 지지':3,'산업·자원·에너지 역량':-1,'교육·인력양성 역량':1,'공공협의·의견수렴 역량':1},'applied_capacity_field_ids':[7,14,16]}
  result=m.freeze_start_capacities(b)
  self.assertEqual(result['total'],1);self.assertEqual(len(result['parts']),3)
  self.assertEqual(result['applied_capacity_field_ids'],[7,14,16])
 def test_legacy_source_zero_and_nonzero(self):
  m=engine()
  for value in (0,1,-1):
   b={'source_field_id':14,'parts':{'조선 행정':4,'왕권파':2,'구형 역량 [legacy]':value},'automatic_modifier_ids':['legacy']}
   self.assertEqual(m.freeze_start_capacities(b)['parts'],{'공공협의·의견수렴 역량':value})
 def test_project_stores_actual_winning_choices_capacities(self):
  m=engine();fixture,_=isolated.published(m)
  event=copy.deepcopy(next(iter(fixture['events'].values())))
  state=m.begin_quarter(m.fresh_state('snapshot-test'));state['cash']=100
  event.update(id='test-project',quarter=0,status='published',type='policy_competition',rules_hash=m.rules_hash())
  for c in event['choices']:
   c['mode']='immediate';c['cash_cost']='0';c['effects_by_grade']={g:[] for g in m.GRADES}
   c['execution_by_grade']={g:('choice' if g in m.SUCCESS else 'winner') for g in m.GRADES}
   field=c['component_spec']['field_id'];name=m.LINKS.FIELDS[field]['name']+' 역량'
   event['bonuses'][str(c['number'])]={'parts':{name:0},'total':0,'source_field_id':field,'excluded':[]}
  actual=event['choices'][1];actual['mode']='project'
  actual['project_spec']={'project_type':'objective','cash':{'min':1,'base':2,'max':3},'duration':{'min':1,'base':2,'max':3},'completion_dc':11}
  field=actual['component_spec']['field_id'];name=m.LINKS.FIELDS[field]['name']+' 역량'
  bonus={'parts':{name:2,'조선 행정':100,'왕권파':3},'total':105,'source_field_id':field,'excluded':[],'applied_capacity_field_ids':[field]}
  event['bonuses']['2']=bonus;event['completion_bonuses']={'2':{'total':999}}
  event['disclosure_hash']=m.digest({k:v for k,v in event.items() if k not in ('status','disclosure_hash')})
  state['events']={event['id']:event}
  m.roll=lambda state,key,sides:10 if key.endswith(':choice:2') else 1
  result=m.resolve_event(state,event['id'],1)
  snapshot=result['projects']['test-project:project']['completion_bonus']
  self.assertEqual(snapshot['parts'],{name:2});self.assertEqual(snapshot['total'],2)

 def test_completion_uses_saved_values_even_if_current_capacity_changes(self):
  m=engine();state,active=isolated.active_project(m)
  state=copy.deepcopy(state);p=state['projects'][active['id']];p['due']=state['quarter_index'];p['rules_hash']=m.rules_hash()
  p['scope_confirmed']=True  # 이 테스트의 복사본에서만 완료 자격 충족; 실제 사업의 검증 게이트는 유지.
  p['completion_bonus']={'parts':{'교육·인력양성 역량':1},'total':1,'source_field_id':7,'rule':'start-capacities'}
  for fields in state['field_capacities'].values():
   for row in fields.values():row['total']=999
  def forbidden(*a,**k):raise AssertionError('완료시 현재 역량 재계산 금지')
  m.completion_basis=forbidden
  original=m.roll
  m.roll=lambda s,key,sides: p['completion_dc'] if key.endswith(':completion') else original(s,key,sides)
  result=m.complete_project(state,p['id'],condition_met=True,reason='검증용 조건 충족')
  record=result['results'][-1];self.assertEqual(record['bonus']['total'],1)
  self.assertEqual(record['final'],p['completion_dc']+1)
if __name__=='__main__':unittest.main()

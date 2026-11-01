import sys as _legacy_sys
from pathlib import Path as _LegacyPath
_legacy_sys.path.insert(0,str(_LegacyPath(__file__).resolve().parents[2]/'tests'))
import legacy_relative_fixture as legacy_fixture
import sys
sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2]/'tests'))
import isolated_game_fixtures as isolated
import copy
import importlib.util
from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]
def engine():
 sp=importlib.util.spec_from_file_location('single_event_engine',ROOT/'표준운영.py');m=importlib.util.module_from_spec(sp);sp.loader.exec_module(m);return legacy_fixture.install_v1(m)
class SingleActualOppositionTests(unittest.TestCase):
 def setUp(self):
  self.m=engine();current,event=isolated.published(self.m,single=True)
  c=event['choices'][0];c['growth_targets']=[];c.pop('growth_distribution',None)
  c['effect_review'].update(primary='dedicated',dedicated_basis='검증용 조사단 설치 경로')
  effect={'kind':'investigation_unit','unit_id':'test-investigation','name':'검증 조사단','mandate':'기록 확인',
          'head_id':event['reporter_id'],'local_investigator_id':event['reporter_id'],'delta':0,'reason':'검증용 조직 설치'}
  c['cash_cost']=1;c['reward_kind']='유료즉시'
  c['effects_by_grade']={g:[effect] if g in self.m.SUCCESS else [] for g in self.m.GRADES}
  c['execution_by_grade']={g:'choice' if g in self.m.SUCCESS else 'none' for g in self.m.GRADES}
  self.event=copy.deepcopy(event)
  self.event['type_reason']='조직 설치에 대한 특정 상대의 방해를 해소하는 것이 핵심이다.'
  self.event['stakeholder_review']=[{'actor':event['opponent']['name'],'interest':'기존 권한 유지','demand':'조사기구 설치 철회','action':event['opponent']['action']}]
  self.event['situation']['stakeholders']=copy.deepcopy(self.event['stakeholder_review'])
  self.event.update(self.m.dependency('사건유형검수').prepare_situation(self.event['situation']))
  for key in ('status','quarter','rules_hash','disclosure_hash','bonuses','opponent_bonus','completion_bonuses'):self.event.pop(key,None)
  for c in self.event['choices']:
   for key in ('economy_multiplier','base_cash_cost','disclosure'):c.pop(key,None)
  self.event['speech']='별도의 조사기구 설치를 청하옵니다.'
  self.event['result_speech']={g:'설치안의 처리 결과를 아뢰옵니다.' for g in self.m.GRADES}
  for c in self.event['choices']:
   c['speech']='조사기구를 구성해 기록을 살피겠사옵니다.'
  self.state=self.m.begin_quarter(self.m.fresh_state('single-opposition-test'));self.state['cash']=10
  self.state['schedule']=[{'id':event['slot_id'],'field_ids':event['field_ids']}]
 def test_single_choice_publishes_and_invalid_number_is_rejected(self):
  s=self.m.publish_event(self.state,self.event)
  self.assertEqual(len(s['events'][self.event['id']]['choices']),1)
  with self.assertRaises(ValueError):self.m.resolve_event(s,self.event['id'],2)
 def test_policy_competition_and_foreign_opposition_keep_three_choices(self):
  for foreign in (False,True):
   event=copy.deepcopy(self.event)
   if foreign:event['opponent']['country']='영국'
   else:event['type']='policy_competition'
   with self.assertRaises(ValueError):self.m.publish_event(self.state,event)
 def test_only_success_creates_investigation_unit(self):
  s=self.m.publish_event(self.state,self.event)
  for succeeds in (True,False):
   self.m.roll=lambda state,key,sides: (1 if key.endswith(':actual_opponent') else 10) if succeeds else (10 if key.endswith(':actual_opponent') else 1)
   result=self.m.resolve_event(s,self.event['id'],1)
   self.assertEqual(bool(result.get('investigation_units')),succeeds)
   self.assertEqual(self.m.num(result['cash']),self.m.num(s['cash'])-(1 if succeeds else 0))
   self.assertEqual(sum(result['factions'].values()),sum(s['factions'].values()))
if __name__=='__main__':unittest.main()

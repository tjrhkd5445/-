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
def load(name):
 sp=importlib.util.spec_from_file_location('test_'+name,ROOT/(name+'.py'));m=importlib.util.module_from_spec(sp);sp.loader.exec_module(m);return legacy_fixture.install_v1(m)
class DialogueValidationTests(unittest.TestCase):
 def setUp(self):
  self.v=load('대사검수')
  self.event={'speech':'서학과 외국인의 왕래에 관한 대응을 논의하옵니다.','result_speech':{'성공':'뜻하신 일을 마쳤사옵니다.'},'choices':[{'number':1,'speech':'관청의 기존 문서를 대조하겠사옵니다.','project_spec':{'result_speech':{'성공':'공사를 마치고 인수하였사옵니다.'}}}], 'bonuses':{'D10':1},'disclosure':{'DC':11},'internal_reason':'역사후보 슬롯 실행원장'}
 def test_operational_terms_outside_dialogue_are_allowed(self):self.assertTrue(self.v.validate_event(self.event))
 def test_each_dialogue_path_is_checked(self):
  for path in ('event','choice','result','project'):
   event=copy.deepcopy(self.event)
   if path=='event':event['speech']='사전 역사후보가 있는 시기이옵니다.'
   if path=='choice':event['choices'][0]['speech']='추가 슬롯으로 편성하겠사옵니다.'
   if path=='result':event['result_speech']['성공']='공개된 집행·성과 기준으로 처리하였사옵니다.'
   if path=='project':event['choices'][0]['project_spec']['result_speech']['성공']='D20과 DC11로 판정하였사옵니다.'
   with self.assertRaises(ValueError):self.v.validate_event(event)
 def test_publish_checks_dialogue_before_mutating_state(self):
  engine=load('표준운영');state=engine.fresh_state('dialogue-test');before=copy.deepcopy(state)
  event=copy.deepcopy(self.event);event['id']='dialogue-check';event['speech']='사전 역사후보가 있사옵니다.'
  with self.assertRaisesRegex(ValueError,'내부 운영 용어 금지'):self.v.validate_event(event)
  with self.assertRaises(ValueError):engine.publish_event(state,event)
  self.assertEqual(state,before)
 def test_existing_unmarked_event_is_not_retroactively_blocked(self):
  renderer=load('표준출력');engine=load('표준운영');state,_=isolated.published(engine)
  event=copy.deepcopy(next(iter(state['events'].values())))
  event.pop('dialogue_validation_version',None);event['speech']='사전 역사후보가 있는 시기이옵니다.'
  self.assertIn('사전 역사후보',renderer.event_block(state,event))
  event['dialogue_validation_version']=1
  with self.assertRaises(ValueError):renderer.event_block(state,event)
if __name__=='__main__':unittest.main()

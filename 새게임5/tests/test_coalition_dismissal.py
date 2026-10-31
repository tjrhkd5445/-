import sys as _legacy_sys
from pathlib import Path as _LegacyPath
_legacy_sys.path.insert(0,str(_LegacyPath(__file__).resolve().parents[2]/'tests'))
import legacy_relative_fixture as legacy_fixture
import copy
import importlib.util
from pathlib import Path
import sys
import unittest
ROOT=Path(__file__).resolve().parents[1]
def engine():
 sp=importlib.util.spec_from_file_location('coalition_test_engine',ROOT/'표준운영.py');m=importlib.util.module_from_spec(sp);sp.loader.exec_module(m);return legacy_fixture.install_v1(m)
class CoalitionDismissalTests(unittest.TestCase):
 def setUp(self):
  self.m=engine();sys.path.insert(0,str(ROOT.parent/'tests'))
  import test_standard_runtime as fixture
  self.s=self.m.begin_quarter(self.m.fresh_state('coalition-dismissal'))
  slot={'id':'dismissal-slot','field_ids':[1,2,3],'node_id':next(iter(self.s['countries']['조선']['nodes']))};self.s['schedule']=[slot]
  e=fixture.event_payload(self.s,slot);e['choices']=e['choices'][:1]
  p={p['name']:p for p in self.s['people'].values()};reporter=p['최은재']['id'];self.target=p['김서령']['id'];self.han=p['한도연']['id']
  e.update(reporter_id=reporter);c=e['choices'][0];c.update(proposer_id=reporter,growth_targets=[])
  c['effect_review'].update(primary='dedicated',dedicated_basis='기존 파직 전용 경로')
  c['basis']['fields']=['행정','민심'];c['basis']['policy_id']=c['policy_id']
  c['basis']['supporting_factions']=[{'faction':'풍양조씨파','supporter_id':self.han,'policy_id':c['policy_id'],'player_text':'풍양조씨 지지를 추가한다.','reason':'파직안 지지 약속'}]
  effect={'kind':'dismissal','person_id':self.target,'office':p['김서령']['office'],'delta':0,'reason':'왕명 파직과 업무 인계'}
  c['effects_by_grade']={g:([effect] if g in self.m.SUCCESS else []) for g in self.m.GRADES}
  c['execution_by_grade']={g:('choice' if g in self.m.SUCCESS else 'none') for g in self.m.GRADES}
  e['opponent']['faction']='안동김씨파';e['opponent']['basis']['fields']=['행정','민심'];e['faction_transfer']={'ours':'왕권파','other':'안동김씨파'}
  self.event=e
 def test_support_uses_current_faction_band_and_does_not_duplicate_primary(self):
  c=self.event['choices'][0];b=c['basis'];base=copy.deepcopy(b);base.pop('supporting_factions')
  a=self.m.basis(self.s,base,[1,2,3],person_id=c['proposer_id'],experience_field_ids=[1]);v=self.m.basis(self.s,b,[1,2,3],person_id=c['proposer_id'],experience_field_ids=[1])
  expected=self.m.band(self.s['factions']['풍양조씨파'],self.m.POLICY['judgment']['faction_bands'])
  self.assertEqual(v['total']-a['total'],expected);self.assertIn('왕권파',v['parts']);self.assertIn('풍양조씨파 지지',v['parts'])
  for mutation in ('duplicate','primary','wrong-person','missing-request','wrong-policy'):
   candidate=copy.deepcopy(b);support=candidate['supporting_factions'][0]
   if mutation=='duplicate':candidate['supporting_factions'].append(copy.deepcopy(support))
   if mutation=='primary':support['faction']='왕권파'
   if mutation=='wrong-person':support['supporter_id']=c['proposer_id']
   if mutation=='missing-request':support.pop('player_text')
   if mutation=='wrong-policy':support['policy_id']='other-policy'
   with self.assertRaises(ValueError):self.m.basis(self.s,candidate,[1,2,3],person_id=c['proposer_id'],experience_field_ids=[1])
 def test_preview_does_not_roll_dismiss_publish_or_change_scores(self):
  self.m.roll=lambda *args:self.fail('사전공개 추첨 금지')
  s=self.m.prepare_opposition(self.s,self.event)
  for key in ('cash','countries','factions','events','results','draws','people','projects','modifiers'):
   self.assertEqual(s[key],self.s[key])
  self.assertEqual(s['event_drafts'][0]['status'],'awaiting_capacity_requests')
  self.assertIn('사전공개',self.m.dependency('표준출력').render_report(s))
 def test_dismissal_only_on_success_and_no_second_faction_transfer(self):
  s=self.m.publish_event(self.s,self.event);before=copy.deepcopy(s)
  for success in (True,False):
   self.m.roll=lambda state,key,sides: (1 if (key.endswith(':actual_opponent')==success) else 10) if sides==10 else 1
   result=self.m.resolve_event(s,self.event['id'],1)
   p=result['people'][self.target]
   self.assertEqual(p['active_at_start'],not success)
   if success:self.assertEqual(p['office'],'전 농상공부대신');self.assertIn('농상공부대신',result['vacant_offices'])
   else:self.assertEqual(p,before['people'][self.target])
   self.assertEqual(result['factions']['풍양조씨파'],before['factions']['풍양조씨파'])
   self.assertEqual(result['cash'],before['cash']);self.assertFalse(result['effects'])
   self.assertEqual(s,before)
if __name__=='__main__':unittest.main()

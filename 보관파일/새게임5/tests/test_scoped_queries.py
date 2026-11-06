import sys as _legacy_sys
from pathlib import Path as _LegacyPath
_legacy_sys.path.insert(0,str(_LegacyPath(__file__).resolve().parents[2]/'tests'))
import legacy_relative_fixture as legacy_fixture
import sys
sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2]/'tests'))
import isolated_game_fixtures as isolated
import contextlib
import copy
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
ROOT=Path(__file__).resolve().parents[1]
def load(name):
 sp=importlib.util.spec_from_file_location('scoped_'+name,ROOT/(name+'.py'));m=importlib.util.module_from_spec(sp);sp.loader.exec_module(m);return legacy_fixture.install_v1(m)
class ScopedQueryTests(unittest.TestCase):
 def setUp(self):
  self.m=load('표준운영');self.q=load('운영조회');self.s,_=isolated.published(self.m)
  self.s['private_audit']={'state':{'secret':'DO_NOT_PRINT'}}
  self.s['dialogue']={'speech':'DO_NOT_PRINT'}
  for e in self.s['events'].values():e['case_context']={'secret':'DO_NOT_PRINT'}
 def test_views_exclude_private_records_and_do_not_mutate(self):
  before=copy.deepcopy(self.s)
  views=[self.q.plan_view(self.s),self.q.capacities_view(self.s)]
  for eid in self.s['events']:views.append(self.q.event_view(self.s,eid,1))
  for r in self.s['results']:views.append(self.q.result_view(self.s,r['id']))
  self.assertNotIn('DO_NOT_PRINT',json.dumps(views))
  self.assertEqual(before,self.s)
 def test_current_and_legacy_capacity_views_use_aggregates_without_modifier_reads(self):
  class NoRead(list):
   def __iter__(self):raise AssertionError('개별 보정 읽기 금지')
  current=self.m.dependency('인물분야').activate(self.s,{'player_text':'43분야 조회 검증'},self.m.SimpleNamespace(**vars(self.m)))
  for state,count in ((self.s,32),(current,43)):
   with self.subTest(fields=count):
    before=copy.deepcopy(state)
    state['modifiers']=NoRead(state['modifiers'])
    view=self.q.capacities_view(state)
    self.assertEqual(len(view['capacities']),count)
    for eid in state['events']:self.q.event_view(state,eid)
    state['modifiers']=before['modifiers']
    self.assertEqual(state,before)
 def test_missing_ids_and_invalid_choice_fail_closed(self):
  for eid in (None,'absent'):
   with self.assertRaises(ValueError):self.q.event_view(self.s,eid)
   with self.assertRaises(ValueError):self.q.result_view(self.s,eid)
  if self.s['events']:
   with self.assertRaises(ValueError):self.q.event_view(self.s,next(iter(self.s['events'])),999)
 def test_history_returns_only_named_event_without_loading_current_state(self):
  with tempfile.TemporaryDirectory() as td:
   archive=load('기록보관')
   archive.write_segment(td,'1836Q1',{'events':{'wanted':{'id':'wanted','title':'대상','choices':[]},'other':{'id':'other','title':'DO_NOT_PRINT'}},'private_audit':'DO_NOT_PRINT'})
   command=['python',str(ROOT/'표준운영.py'),'--state',str(Path(td)/'absent.json'),'history-query','--year','1836','--quarter','1','--event','wanted']
   output=subprocess.check_output(command,text=True)
   self.assertEqual(json.loads(output)['event_id'],'wanted');self.assertNotIn('DO_NOT_PRINT',output)
   self.assertFalse((Path(td)/'absent.json').exists())
   with self.assertRaises(ValueError):self.q.history_view([],None)
 def test_inspection_cli_is_read_only(self):
  with tempfile.TemporaryDirectory() as td:
   path=Path(td)/'state.json';self.m.save_state(path,self.s)
   renderer=self.m.dependency('표준출력');renderer.write_views(self.s,td)
   paths=[path,*[Path(td)/name for name in ('출력검수.json','점수표.md','보정치.md')]]
   before={p:p.read_bytes() for p in paths}
   for command in ('inspect-plan','status'):
    output=subprocess.check_output(['python',str(ROOT/'표준운영.py'),'--state',str(path),command],text=True)
    self.assertIn('revision',json.loads(output))
    self.assertEqual(before,{p:p.read_bytes() for p in paths})

 def test_backup_verification_does_not_load_game_state(self):
  with tempfile.TemporaryDirectory() as td:
   m=self.m;original=m.dependency
   class Backup:
    @staticmethod
    def verify(repo):return {'commit':'test','remote_head_matches':True}
   m.dependency=lambda name:Backup if name=='백업검수' else original(name)
   m.read_state=lambda path:(_ for _ in ()).throw(AssertionError('백업 검사에서 원장 로딩'))
   previous=sys.argv
   try:
    sys.argv=['표준운영.py','--state',str(Path(td)/'absent.json'),'backup-verify']
    with contextlib.redirect_stdout(io.StringIO()) as out:m.main()
    self.assertEqual(json.loads(out.getvalue())['commit'],'test')
    self.assertFalse((Path(td)/'absent.json').exists())
    self.assertFalse((Path(td)/'absent.json.lock').exists())
   finally:sys.argv=previous
if __name__=='__main__':unittest.main()

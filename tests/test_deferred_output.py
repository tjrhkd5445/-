import copy
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
from test_standard_runtime import e, r, open_planned, event_payload

class DeferredOutput(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.folder=Path(self.temp.name);self.path=self.folder/'실행원장.json'
        self.state=open_planned(e.fresh_state('deferred-output'));self.event=event_payload(self.state,self.state['schedule'][0])
        e.save_state(self.path,self.state);r.write_views(self.state,self.folder)
        self.payload=self.folder/'input.json';self.payload.write_text(json.dumps(self.event,default=str))
    def invoke(self,command,*args):
        out=io.StringIO();original=e.dependency
        with patch.object(sys,'argv',['표준운영','--state',str(self.path),command,*args]),patch.object(e,'dependency',side_effect=lambda name:r if name=='표준출력' else original(name)),redirect_stdout(out):e.main()
        return out.getvalue()
    def snapshots(self):return {name:(self.folder/name).read_bytes() for name in ('점수표.md','보정치.md','출력검수.json')}
    def publish(self,defer=True):return self.invoke('publish','--input',str(self.payload),*(['--defer-output'] if defer else []))
    def test_deferred_save_final_matches_immediate_outputs(self):
        before=self.snapshots();expected=e.publish_event(self.state,self.event)
        text=self.publish();actual=e.read_state(self.path)
        self.assertEqual(actual,json.loads(json.dumps(expected,default=str)))
        self.assertEqual(self.snapshots(),before);self.assertEqual(json.loads(text)['output_status'],'deferred')
        with self.assertRaisesRegex(ValueError,'버전 불일치'):r.verify_views(actual,self.folder)
        saved=self.path.read_bytes();view=json.loads(self.invoke('finalize-output'))
        self.assertEqual(view['output_status'],'verified');self.assertEqual(self.path.read_bytes(),saved)
        with tempfile.TemporaryDirectory() as other:
            r.write_views(actual,other)
            for name,value in self.snapshots().items():self.assertEqual(value,(Path(other)/name).read_bytes())
    def test_internal_aggregates_and_checks_still_run(self):
        with patch.object(e,'refresh_views',wraps=e.refresh_views) as refresh,patch.object(e,'valid_state',wraps=e.valid_state) as valid,patch.object(r,'write_views',wraps=r.write_views) as output:
            self.publish();self.assertGreater(refresh.call_count,0);self.assertGreater(valid.call_count,0);output.assert_not_called()
    def test_many_commands_write_once_at_end_and_match_sequential_state(self):
        self.publish()
        with patch.object(r,'write_views',wraps=r.write_views) as output:
            self.invoke('resolve','--event',self.event['id'],'--choice','1','--defer-output')
            output.assert_not_called();self.invoke('finalize-output');self.assertEqual(output.call_count,1)
        expected=e.resolve_event(e.publish_event(self.state,self.event),self.event['id'],1)
        self.assertEqual(e.read_state(self.path),json.loads(json.dumps(expected,default=str)))
    def test_failed_later_command_preserves_saved_state_and_recovers_without_roll(self):
        self.publish();before=self.path.read_bytes()
        with self.assertRaises(ValueError):self.publish()
        self.assertEqual(self.path.read_bytes(),before)
        with patch.object(e,'roll',side_effect=AssertionError('재판정 금지')):self.invoke('finalize-output')
        self.assertEqual(self.path.read_bytes(),before)
    def test_stale_deliver_and_verify_block_before_remote(self):
        self.publish()
        with patch.object(r.BACKUP,'verify',side_effect=AssertionError('오래된 출력은 원격 확인 전에 차단')):
            for command in ('deliver','verify'):
                with self.subTest(command=command),self.assertRaisesRegex(ValueError,'버전 불일치'):self.invoke(command)
    def test_git_backup_ignores_stale_outputs_and_does_not_read_state(self):
        self.publish();saved=self.path.read_bytes();views=self.snapshots();original=e.dependency
        checker=type('Backup',(),{'verify':staticmethod(lambda repo:{'commit':'test','remote_head_matches':True})})
        with patch.object(e,'dependency',side_effect=lambda name:checker if name=='백업검수' else original(name)),patch.object(e,'read_state',side_effect=AssertionError('Git 검수에서 원장 조회 금지')),patch.object(r,'verify_views',side_effect=AssertionError('Git 검수에서 출력 검수 금지')):
            result=json.loads(self.invoke('backup-verify'))
        self.assertEqual(result['commit'],'test')
        self.assertEqual(self.path.read_bytes(),saved);self.assertEqual(self.snapshots(),views)
    def test_default_still_updates_outputs(self):
        with patch.object(r,'write_views',wraps=r.write_views) as output:self.publish(False);self.assertEqual(output.call_count,1)
        self.assertTrue(r.verify_views(e.read_state(self.path),self.folder))
    def test_read_only_and_final_commands_reject_defer(self):
        before=self.path.read_bytes()
        for command in ('status','finalize-output','refresh','verify','backup-verify','deliver','inspect-plan'):
            with self.subTest(command=command),self.assertRaisesRegex(ValueError,'원장 변경 명령'):self.invoke(command,'--defer-output')
        self.assertEqual(self.path.read_bytes(),before)
    def test_output_failure_after_save_recovers_without_rejudgment(self):
        with patch.object(r,'write_views',side_effect=OSError('출력 파일 쓰기 실패')):
            with self.assertRaisesRegex(RuntimeError,'판정을 재실행하지 말고'):self.publish(False)
        saved=self.path.read_bytes();self.assertIn(self.event['id'],e.read_state(self.path)['events'])
        self.invoke('finalize-output');self.assertEqual(self.path.read_bytes(),saved)
    def test_corrupt_output_is_rebuilt_and_finalization_idempotent(self):
        self.publish();self.invoke('finalize-output');saved=self.path.read_bytes()
        (self.folder/'점수표.md').write_text('손상')
        with self.assertRaises(ValueError):self.invoke('verify')
        self.invoke('finalize-output');first=self.snapshots();self.invoke('finalize-output')
        self.assertEqual(self.snapshots(),first);self.assertEqual(self.path.read_bytes(),saved)

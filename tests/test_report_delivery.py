import copy
import hashlib
import json
import sys
import io
from contextlib import redirect_stdout
from unittest.mock import patch
import tempfile
import unittest
from pathlib import Path
from test_standard_runtime import e, r, open_planned, event_payload


class ReportDeliveryTests(unittest.TestCase):
    def setUp(self):
        self.backup=patch.object(r.BACKUP,'verify',return_value={'remote_head_matches':True,'branch':'test-branch','commit':'test-commit'})
        self.backup_mock=self.backup.start();self.addCleanup(self.backup.stop)

    def test_roleplay_agreement_reports_saved_effects_without_inventing_dice(self):
        record = dict(title='자문단 비용 합의', kind='event', grade='성공',
                      judgment_mode='roleplay_agreement', speech='지원 한도를 합의하였습니다.',
                      agreement=dict(terms=['숙식·운송 총지원 상한 현금 1', '실제 지출은 집행 시 정산']),
                      cash_before=2.66, cash_after=2.66,
                      changes=[dict(label='영국 태도', before=60, after=61)], deferred=[])
        before = copy.deepcopy(record)
        body = r.result_block(record, {})
        self.assertIn('합의 확정 (성공)', body)
        self.assertIn('영국 태도 60.00 → 61.00', body)
        self.assertIn('총지원 상한 현금 1', body)
        self.assertNotIn('주사위', body)
        self.assertNotIn('성공 이상', body)
        self.assertEqual(record, before)

    def test_held_slots_report_saved_reasons_without_mutation(self):
        s=e.fresh_state('held-report')
        s['schedule']=[{'id':'central-2','core_target':'청나라','generation_stage':'awaiting_player_decision',
            'generation_block':{'reason':'적격 후보 없음'},
            'diplomacy_candidate_review':{'청나라':{'excluded':[{'name':'친선 사절','reasons':['재발 대기기간']}]}}}]
        before=copy.deepcopy(s)
        body=r.render_report(s)
        for text in ('보류 사건','central-2','청나라','적격 후보 없음','친선 사절','재발 대기기간'):
            self.assertIn(text,body)
        self.assertEqual(s,before)
        s['schedule'][0]['generation_stage']='awaiting_situation'
        self.assertNotIn('보류 사건',r.render_report(s))
        s['schedule'][0]['player_hold']={'status':'pending','player_text':'중앙2 잠시 보류'}
        self.assertIn('중앙2 잠시 보류',r.render_report(s))
        s['schedule'][0].pop('player_hold')
        s['schedule'][0]['generation_stage']='awaiting_player_decision'
        s['schedule'][0].pop('generation_block')
        self.assertIn('보류 사유 미기록',r.render_report(s))

    def invoke_cli(self,path,candidate):
        output=io.StringIO();original=e.dependency
        with patch.object(sys,'argv',['표준운영','--state',str(path),'deliver','--candidate-body',str(candidate)]), patch.object(e,'dependency',side_effect=lambda name:r if name=='표준출력' else original(name)),redirect_stdout(output):
            e.main()
        return output.getvalue().encode()

    def test_scoped_delivery_preserves_state_and_omits_other_events(self):
        s=open_planned(e.fresh_state('scope'))
        one=event_payload(s,s['schedule'][0]);two=event_payload(s,s['schedule'][1]);one['title']='첫 번째 사건';two['title']='두 번째 사건'
        s=e.publish_event(s,one);s=e.publish_event(s,two);before=copy.deepcopy(s)
        with tempfile.TemporaryDirectory() as folder:
            r.write_views(s,folder)
            body=r.deliver_report(s,folder,event_ids=[one['id']])
            self.assertIn('첫 번째 사건',body);self.assertNotIn('두 번째 사건',body)
            with self.assertRaises(ValueError):r.deliver_report(s,folder,event_ids=['unknown'])
        self.assertEqual(s,before)

    def test_delivery_reports_results_when_only_backup_fails(self):
        s=e.fresh_state('backup-failure')
        with tempfile.TemporaryDirectory() as folder:
            r.write_views(s,folder)
            self.backup_mock.side_effect=r.BACKUP.BackupIncomplete('원격 백업 미완료')
            body=r.deliver_report(s,folder)
            self.assertIn('원격 백업 미완료',body)
            self.assertNotIn('원격 push 확인',body)

    def test_verbatim_cli_and_no_mutation(self):
        s=open_planned(e.fresh_state('delivery'))
        s=e.publish_event(s,event_payload(s,s['schedule'][0]))
        with tempfile.TemporaryDirectory() as directory:
            folder=Path(directory);path=folder/'실행원장.json';e.save_state(path,s)
            r.write_views(s,folder);before=copy.deepcopy(s);saved=path.read_bytes()
            original=r.deliver_report(s,folder)
            self.assertEqual(r.deliver_report(s,folder,original),original)
            self.assertIn('/outputs/portraits/',original)
            self.assertIn('test-branch',original);self.assertIn('test-commit',original)
            self.assertFalse((folder/'보고서.md').exists())
            candidate=folder/'candidate.txt';candidate.write_bytes(original.encode())
            self.assertEqual(self.invoke_cli(path,candidate),original.encode())
            for altered in (original.strip(),original.replace('예상효과','효과'),original+'\n'):
                self.assertNotEqual(altered,original)
                candidate.write_bytes(altered.encode())
                with self.assertRaises(ValueError):self.invoke_cli(path,candidate)
            self.assertEqual(s,before);self.assertEqual(path.read_bytes(),saved)

    def test_legacy_report_is_ignored_and_views_still_detect_tampering(self):
        s=e.fresh_state('tamper')
        with tempfile.TemporaryDirectory() as directory:
            folder=Path(directory);r.write_views(s,folder)
            original=r.deliver_report(s,folder)
            legacy=folder/'보고서.md';legacy.write_text('과거 보고서·현재 전달에 사용하지 않음')
            self.assertEqual(r.deliver_report(s,folder),original)
            with self.assertRaises(ValueError):r.deliver_report(s,folder,legacy.read_text())
            path=folder/'점수표.md';path.write_text('수동 변경')
            with self.assertRaises(ValueError):r.deliver_report(s,folder)
            r.write_views(s,folder);self.assertEqual(r.deliver_report(s,folder),original)
            s['revision']+=1
            with self.assertRaises(ValueError):r.deliver_report(s,folder)

if __name__=='__main__':unittest.main()

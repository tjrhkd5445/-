import copy
import hashlib
import json
import subprocess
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

    def invoke_cli(self,path,candidate):
        output=io.StringIO();dependency=e.dependency
        with patch.object(sys,'argv',['표준운영','--state',str(path),'deliver','--candidate-body',str(candidate)]), patch.object(e,'dependency',side_effect=lambda name:r if name=='표준출력' else dependency(name)),redirect_stdout(output):
            e.main()
        return output.getvalue().encode()

    def test_delivery_is_blocked_when_backup_fails(self):
        s=e.fresh_state('backup-failure')
        with tempfile.TemporaryDirectory() as folder:
            r.write_views(s,folder)
            self.backup_mock.side_effect=r.BACKUP.BackupIncomplete('원격 백업 미완료')
            with self.assertRaises(r.BACKUP.BackupIncomplete):r.deliver_report(s,folder)

    def test_verbatim_cli_and_no_mutation(self):
        s=open_planned(e.fresh_state('delivery'))
        s=e.publish_event(s,event_payload(s,s['schedule'][0]))
        before=copy.deepcopy(s)
        with tempfile.TemporaryDirectory() as directory:
            folder=Path(directory);e.save_state(folder/'실행원장.json',s)
            r.write_views(s,folder)
            before=copy.deepcopy(s)
            original=r.deliver_report(s,folder)
            self.assertTrue((folder/'보고서.md').exists())
            self.assertEqual(r.deliver_report(s,folder,original),original)
            self.assertIn('/outputs/portraits/',original)
            candidate=folder/'candidate.txt';candidate.write_bytes(original.encode())
            self.assertEqual(self.invoke_cli(folder/'실행원장.json',candidate),original.encode())
            candidate.write_bytes((original+' ').encode())
            with self.assertRaises(ValueError):self.invoke_cli(folder/'실행원장.json',candidate)
            self.assertEqual(s,before)
            for altered in (original.strip(),original.replace('예상효과','효과'),original+'\n'):
                with self.assertRaises(ValueError):r.deliver_report(s,folder,altered)

    def test_hash_manifest_cannot_hide_rewritten_report(self):
        s=e.fresh_state('tamper')
        with tempfile.TemporaryDirectory() as directory:
            folder=Path(directory);r.write_views(s,folder)
            path=folder/'보고서.md';path.write_text('수동으로 재편집한 보고서')
            with self.assertRaises(ValueError):r.deliver_report(s,folder)
            manifest=json.loads((folder/'출력검수.json').read_text())
            manifest['files']['보고서.md']=hashlib.sha256(path.read_bytes()).hexdigest()
            (folder/'출력검수.json').write_text(json.dumps(manifest))
            with self.assertRaises(ValueError):r.deliver_report(s,folder)
            r.write_views(s,folder)
            self.assertTrue(r.deliver_report(s,folder))
            s['revision']+=1
            with self.assertRaises(ValueError):r.deliver_report(s,folder)

if __name__=='__main__':unittest.main()

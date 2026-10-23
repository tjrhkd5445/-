import subprocess,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from 백업검수 import verify,BackupIncomplete
from 턴처리 import TurnProcessor

class BackupVerification(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        base=Path(self.tmp.name);self.repo=base/'work';self.remote=base/'remote.git'
        subprocess.run(['git','init','--bare',str(self.remote)],check=True,capture_output=True)
        subprocess.run(['git','init','-b','game-test',str(self.repo)],check=True,capture_output=True)
        self.git('config','user.name','Backup Test');self.git('config','user.email','backup@example.test')
        self.git('config','commit.gpgsign','false')
        self.file=self.repo/'state.json';self.file.write_text('{}\n')
        self.git('add','state.json');self.git('commit','-m','initial')
        self.git('remote','add','origin',str(self.remote));self.git('push','origin','HEAD')

    def git(self,*args):
        return subprocess.run(['git','-C',str(self.repo),*args],check=True,capture_output=True,text=True).stdout.strip()

    def test_clean_pushed_head_passes_without_writing(self):
        before=self.git('status','--porcelain')
        result=verify(self.repo)
        self.assertEqual(result['commit'],self.git('rev-parse','HEAD'))
        self.assertEqual(result['branch'],'game-test')
        self.assertTrue(result['remote_head_matches'])
        self.assertEqual(self.git('status','--porcelain'),before)

    def test_dirty_staged_and_untracked_changes_block(self):
        for stage in (False,True):
            self.file.write_text('{"changed":true}\n')
            if stage:self.git('add','state.json')
            with self.assertRaisesRegex(BackupIncomplete,'커밋되지 않은'):verify(self.repo)
        self.git('reset','--hard','HEAD')
        (self.repo/'new-rule.json').write_text('{}')
        with self.assertRaisesRegex(BackupIncomplete,'커밋되지 않은'):verify(self.repo)

    def test_committed_unpushed_blocks_then_push_only_retry_passes(self):
        self.file.write_text('{"changed":true}\n');self.git('add','state.json');self.git('commit','-m','change')
        before=self.file.read_text()
        with self.assertRaisesRegex(BackupIncomplete,'일치하지'):verify(self.repo)
        self.git('push','origin','HEAD')
        self.assertTrue(verify(self.repo)['remote_head_matches'])
        self.assertEqual(self.file.read_text(),before)

    def test_stale_remote_tracking_ref_does_not_prove_backup(self):
        # 로컬 origin 추적참조가 맞아도 실제 원격 브랜치가 없으면 실패한다.
        self.git('push','origin','--delete','game-test')
        self.git('update-ref','refs/remotes/origin/game-test',self.git('rev-parse','HEAD'))
        with self.assertRaises(BackupIncomplete):verify(self.repo)

    def test_detached_head_and_unreachable_remote_block(self):
        self.git('checkout','--detach')
        with self.assertRaises(BackupIncomplete):verify(self.repo)
        self.git('checkout','game-test');self.git('remote','set-url','origin',str(self.repo/'missing'))
        with self.assertRaises(BackupIncomplete):verify(self.repo)

    def test_final_delivery_checks_backup_after_body_validation(self):
        processor=TurnProcessor(self.repo)
        with patch('보고전달검수.verify',return_value='검수된 본문'):
            self.assertEqual(processor.deliver_report(),'검수된 본문')
            self.file.write_text('changed')
            with self.assertRaises(BackupIncomplete):processor.deliver_report()

    def test_remote_check_timeout_blocks(self):
        with patch('백업검수.subprocess.run',side_effect=subprocess.TimeoutExpired('git',20)):
            with self.assertRaisesRegex(BackupIncomplete,'시간 초과'):verify(self.repo)

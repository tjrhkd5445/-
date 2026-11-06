import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest

spec=importlib.util.spec_from_file_location('new_backup',Path(__file__).resolve().parents[1]/'새게임5/백업검수.py')
b=importlib.util.module_from_spec(spec);spec.loader.exec_module(b)


class BackupGateTests(unittest.TestCase):
    def git(self,*args,cwd=None):
        return subprocess.run(['git',*args],cwd=cwd or self.repo,capture_output=True,text=True,check=True).stdout.strip()

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.repo=Path(self.temp.name)/'repo';self.repo.mkdir()
        remote=Path(self.temp.name)/'remote.git'
        self.git('init','--bare',str(remote));self.git('init','-b','game')
        self.git('config','user.name','test');self.git('config','user.email','test@example.invalid')
        self.git('remote','add','origin',str(remote))
        (self.repo/'state.json').write_text('{}')
        self.git('add','state.json');self.git('commit','-m','initial');self.git('push','-u','origin','game')

    def test_real_remote_match_and_uncommitted_or_unpushed_block(self):
        result=b.verify(self.repo)
        self.assertTrue(result['remote_head_matches'])
        self.assertEqual(result['commit'],self.git('rev-parse','HEAD'))
        (self.repo/'new.json').write_text('{}')
        with self.assertRaises(b.BackupIncomplete):b.verify(self.repo)
        self.git('add','new.json');self.git('commit','-m','next')
        with self.assertRaises(b.BackupIncomplete):b.verify(self.repo)
        self.git('push','origin','game')
        self.assertTrue(b.verify(self.repo)['remote_head_matches'])

    def test_missing_remote_and_detached_head_block(self):
        self.git('checkout','--detach')
        with self.assertRaises(b.BackupIncomplete):b.verify(self.repo)
        self.git('checkout','game');self.git('remote','remove','origin')
        with self.assertRaises(b.BackupIncomplete):b.verify(self.repo)

if __name__=='__main__':unittest.main()

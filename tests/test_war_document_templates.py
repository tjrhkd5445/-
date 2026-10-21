import copy,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs'))
from 게임자료 import load
from 전쟁문서 import render_documents,export

class WarDocumentTemplates(unittest.TestCase):
    def setUp(self):
        self.s=load();self.p=next(p for p in self.s['projects'] if p.get('fronts'))

    def test_complete_sections_and_read_only(self):
        before=copy.deepcopy(self.s);docs=render_documents(self.s,self.p)
        for heading in ['집결·초기 진출','진출 경로','항공 지원','함대별 계획 편성','잔여 장비·기종별 배분','단계별 육상·항공 배치','단계별 해군·항공지원·장비보정','집결·수송 완료 조건','유지되는 전쟁·조약 규칙','비용 재검토','현재 진행']:
            self.assertIn(heading,docs['overview'])
        for heading in ['전체 보유 전력','작전 단계','공개 비행장','방어 병력 잔존·재합류','장비 잔존·재합류','전투기 지원 우리/적','폭격기 지원 우리/적']:
            self.assertIn(heading,docs['comparison'])
        self.assertIn('최초 계획',docs['comparison'])
        self.assertEqual(self.s,before)
        self.assertEqual(docs,render_documents(self.s,self.p))

    def test_two_files_export_and_idempotence(self):
        self.p['document_file']='1933년 시험전쟁.md'
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)/'현재 사용 폴더';folder.mkdir()
            sentinel=folder/'설정집.md';sentinel.write_text('유지')
            changed=export(self.s,tmp)
            self.assertEqual(set(changed),{'1933년 시험전쟁.md','1933년 시험전쟁_전력비교.md'})
            self.assertEqual(export(self.s,tmp),[])
            self.assertEqual(sentinel.read_text(),'유지')

    def test_archived_document_opt_out_is_preserved(self):
        self.p['document_file']=None
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp)/'현재 사용 폴더').mkdir()
            self.assertEqual(export(self.s,tmp),[])

    def test_companion_symlink_is_rejected_before_any_write(self):
        self.p['document_file']='1933년 시험전쟁.md'
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)/'현재 사용 폴더';folder.mkdir()
            target=Path(tmp)/'보존';target.write_text('유지')
            (folder/'1933년 시험전쟁_전력비교.md').symlink_to(target)
            with self.assertRaises(ValueError):export(self.s,tmp)
            self.assertFalse((folder/'1933년 시험전쟁.md').exists())
            self.assertEqual(target.read_text(),'유지')

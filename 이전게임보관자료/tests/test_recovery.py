import copy,hashlib,json,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'outputs'))
from 게임자료 import load,RecoveryRequired,digest
from 판정지원 import grade,tier,faction_tier,named_bonuses,mechanical_basis
from 수치효과 import signed_change,project_start_adjustment,pay,transfer_faction,apply_national
from 사업보정재사용 import remember,reuse
from 상대입장채택 import final_opponent
from 실제대항착수 import resolve
from 경량검수 import inspect
from 보고출력 import render_results

class RecoveryTests(unittest.TestCase):
    def setUp(self):
        from game_fixture import baseline_state
        self.s=baseline_state()
    def test_snapshot_and_archive_integrity(self):
        self.assertEqual(self.s['national']['교육'],347);self.assertEqual(self.s['national']['외교'],450)
        self.assertEqual(self.s['national']['현금'],2);self.assertEqual(self.s['reserve']['score'],2)
        self.assertEqual(sum(x['score'] for x in self.s['factions']),100)
        archive=ROOT/'outputs/보관 자료/163턴 원본'
        for name,value in json.loads((archive/'원본검증.json').read_text()).items():
            if Path(name).name=='왕실.md':continue  # 사용자 읽기·쓰기 금지
            self.assertEqual(hashlib.sha256((archive/name).read_bytes()).hexdigest(),value)
    def test_recovered_ledgers(self):self.assertEqual(inspect(state=self.s),[])
    def test_grade_boundaries(self):
        for margin,value in [(8,'초성공'),(4,'대성공'),(0,'성공'),(-1,'실패'),(-4,'대실패'),(-8,'초실패')]:self.assertEqual(grade(margin,True),value)
        self.assertEqual(grade(0),'성공')
    def test_unknown_does_not_become_zero(self):
        missing_carry=copy.deepcopy(self.s);missing_carry['score_change_carry']['national']['농림수산']=None
        with self.assertRaises(RecoveryRequired):apply_national(missing_carry,'농림수산',1)
        missing=copy.deepcopy(self.s);next(f for f in missing['foreign'] if f['country']=='일본')['scores']=None
        with self.assertRaises(RecoveryRequired):mechanical_basis(missing,{'national_country':'일본','national_fields':['해군','외교'],'political_faction':'친일파'})
        with self.assertRaises(RecoveryRequired):named_bonuses(self.s,[{'keyword':'미등록 역량','apply':True,'reason':'미등록'}])
    def test_capacity_cap_and_dedup(self):
        reviews=[{'keyword':n,'apply':True,'reason':'실제 활동'} for n in ['군수생산·국산화 역량','군 인력양성·동원준비 역량','연구·기술개발 역량','군수생산·국산화 역량']]
        mods,_=named_bonuses(self.s,reviews);self.assertEqual(sum(mods.values()),5)
    def test_symmetric_attenuation(self):
        self.assertEqual(signed_change(390,-.5,-1,.5),(389,0.0,-1))
        self.assertEqual(signed_change(344,.25,4,.5),(346,.25,2))
    def test_combined_start_adjustment_and_minimum(self):
        cash={'min':3,'base':4,'max':6};time={'min':3,'base':4,'max':6}
        self.assertEqual(project_start_adjustment(cash,time,'대성공'),{'schedule':3,'cash':4})
        self.assertEqual(project_start_adjustment(cash,time,'초성공'),{'schedule':3,'cash':3})
        self.assertEqual(project_start_adjustment(cash,time,'실패'),{'schedule':4,'cash':4})
        self.assertEqual(project_start_adjustment(cash,time,'초실패'),{'schedule':6,'cash':4})
    def test_reserve_before_debt(self):
        s=copy.deepcopy(self.s);s['national']['현금']=4;s['reserve']['score']=3
        after,c=pay(s,5,reserve_authorized=True)
        self.assertEqual(after['national']['현금'],0);self.assertEqual(after['reserve']['score'],2)
        self.assertEqual(c['reserve_withdrawn'],1)
        with self.assertRaises(ValueError):pay(s,8)
    def test_transfer_and_final_rival(self):
        s,c=transfer_faction(self.s,'친소파','친미파',10)
        self.assertEqual(sorted(x['after']-x['before'] for x in c),[-10,10]);self.assertEqual(sum(f['score'] for f in s['factions']),100)
        self.assertEqual(final_opponent([{'option_number':3,'final':20},{'option_number':2,'final':20}])['option_number'],2)
    def test_saved_review_change_detection(self):
        p=copy.deepcopy(self.s['projects'][-1]);remember(self.s,p,p['saved_bonus_assessment']);self.assertEqual(len(reuse(self.s,p)),3)
        p['objective']='변경된 목표'
        with self.assertRaises(RecoveryRequired):reuse(self.s,p)
    def test_saved_review_does_not_reinfer_for_numeric_bonus_changes(self):
        s=copy.deepcopy(self.s);p=s['projects'][-1]
        remember(s,p,p['saved_bonus_assessment']);expected=reuse(s,p)
        next(b for b in s['explicit_bonuses'] if b['keyword']==p['player_named_bonuses'][0])['bonus']+=1
        self.assertEqual(reuse(s,p),expected)
    def test_failed_project_no_registration_or_due(self):
        d={'effect_plan':{'stage':'project_start'},'failure_execution':{'mode':'not_started','starts':False,'spent_cash':0,'basis':'예산거절','summary':'미착수'}}
        self.assertEqual(resolve(self.s,{'interaction_type':'actual_opposition'},d,{},'실패'),{'starts':False,'cost':0,'duration':None,'due':None})
    def test_read_only_report(self):
        before=digest(self.s);report=render_results(self.s)
        self.assertIn('246턴 결과',report);self.assertIn('보수당',report);self.assertEqual(digest(self.s),before)
    def test_original_historical_party_label_preserved(self):
        self.assertIn('법무대신·수구파',render_results(self.s,243))
        self.assertIn('농상공부대신·친중파',render_results(self.s,244))

if __name__=='__main__':unittest.main()

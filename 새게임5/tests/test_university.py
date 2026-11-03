import copy
import sys
import unittest
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import 대학설립 as uni

class UniversityTests(unittest.TestCase):
    def engine(self):
        def require(ok,message):
            if not ok:raise ValueError(message)
        return SimpleNamespace(require=require,text=lambda s:isinstance(s,str) and bool(s.strip()),num=lambda n:Decimal(str(n)))

    def test_deferred_payment_exactly_once_and_not_early(self):
        e=self.engine()
        s={'quarter_index':28,'cash':Decimal('4.01'),'projects':{},'settlements':[]}
        p={'id':'university:project','paid':Decimal(13),'choice':{'project_spec':{'university':{'faculties':[{'id':'law','facility_capacity':{'field_id':107}}]}}}}
        s['projects'][p['id']]=p
        uni.start(s,p,{'due':29,'player_text':'다음 분기 세입 후 일괄 지급'},[],e)
        self.assertEqual(p['paid'],0)
        self.assertEqual(p['payable'],13)
        uni.settle(s,e)
        self.assertEqual(s['cash'],Decimal('4.01'))
        s.update(quarter_index=29,cash=Decimal('17.5'))
        uni.settle(s,e);uni.settle(s,e)
        self.assertEqual(s['cash'],Decimal('4.5'))
        self.assertEqual(p['paid'],13)
        self.assertEqual(p['payable'],0)
        self.assertEqual(len(s['settlements']),1)

    def test_insufficient_payment_does_not_mark_paid_or_borrow(self):
        e=self.engine()
        s={'quarter_index':29,'cash':Decimal(2),'projects':{},'settlements':[],
           'deferred_project_payments':[{'status':'pending','due':29,'amount':13}]}
        with self.assertRaises(ValueError):uni.settle(s,e)
        self.assertEqual(s['cash'],2)
        self.assertEqual(s['deferred_project_payments'][0]['status'],'pending')

    def test_payment_requires_explicit_next_tax_quarter(self):
        e=self.engine();s={'quarter_index':28}
        c={'project_spec':{'university':{'deferred_payment':{'due':29,'player_text':'다음 분기 세입 후 지급'}}}}
        self.assertEqual(uni.payment(s,c,e)['due'],29)
        for p in ({'due':29,'player_text':''},{'due':30,'player_text':'승인'}):
            bad=copy.deepcopy(c);bad['project_spec']['university']['deferred_payment']=p
            with self.assertRaises(ValueError):uni.payment(s,bad,e)

    def test_only_faculties_receive_separate_growth(self):
        called=[];e=self.engine()
        e.apply_growth=lambda s,c,g,k,*a:called.append((c['policy_id'],k))
        original=uni.faculty_choice
        uni.faculty_choice=lambda s,c,r,e:{'policy_id':r['id']}
        try:
            c={'project_spec':{'university':{'faculties':[{'id':'admin'},{'id':'business'},{'id':'law'}]}}}
            uni.growth({},c,'성공','completion',[],[],e)
        finally:uni.faculty_choice=original
        self.assertEqual([r[0] for r in called],['admin','business','law'])
        self.assertEqual(len(set(k for _,k in called)),3)

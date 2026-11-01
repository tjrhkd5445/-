import copy
import unittest
from decimal import Decimal as D
from test_standard_runtime import e,r

m=e.dependency('교역시설재정')


class TradeFacilityFinanceTests(unittest.TestCase):
    def state(self):
        s=e.fresh_state('expanded-finance');s['quarter_index']=0
        node=next(iter(s['countries']['조선']['nodes']))
        s['public_facilities']={'workshop':{'facility_id':'workshop','name':'시험공방','source_project_id':'workshop-project','base_construction_cost':'4',
            'net_yield_rate':'0.05','operating_from':0,'completed_quarter':0,'state_share_schedule':[{'start':0,'end':None,'state_share':'1'}]}}
        s['diplomacy_registry']=e.dependency('외교사건').initial_registry(s)
        for profile in s['diplomacy_registry']['countries'].values():profile['trade_active']=False
        s['diplomacy_registry']['countries']['영국'].update(relation='established',trade_active=None,treaties=[{'id':'test-treaty','status':'active','type':'수교·통상','start_quarter':0,'end_quarter':None}])
        s['attitudes']['영국']=60
        m.activate(s,{'player_text':'사용자 승인','facility_bases':{'workshop':{'country':'조선','node_ids':[node],'fields':['산업','기술']}}})
        return s,node

    def test_usage_baseline_square_root_decline_and_no_duplicate_activation(self):
        s,node=self.state();f=s['public_facilities']['workshop'];self.assertEqual(m.usage_multiplier(s,f),1)
        for field in ('산업','기술'):s['countries']['조선']['nodes'][node]['scores'][field]*=4
        self.assertEqual(m.usage_multiplier(s,f),2)
        for field in ('산업','기술'):s['countries']['조선']['nodes'][node]['scores'][field]/=16
        self.assertEqual(m.usage_multiplier(s,f),D('.5'))
        with self.assertRaises(ValueError):m.activate(s,{'player_text':'중복'})
        f['net_yield_rate']='0';m.accrue(s);self.assertEqual(s['trade_facility_finance']['accrual']['0']['facilities']['workshop']['amount'],0)

    def test_customs_formula_and_eligibility(self):
        s,node=self.state();preview=m.customs_preview(s)
        sums={f:sum(D(str(n['scores'][f])) for n in s['countries']['조선']['nodes'].values()) for f in ['상업','교통·통신','농림수산','산업','재정']}
        expected=min(sums['상업'],sums['교통·통신'],(sums['농림수산']+sums['산업'])/2)/10*D('.6')/D('1.6')*D('.05')*min(D(1),sums['재정']/sums['상업'])
        self.assertEqual(preview['annual_net'],expected)
        profile=s['diplomacy_registry']['countries']['영국']
        profile['trade_active']=False;self.assertEqual(m.customs_preview(s)['annual_net'],0)
        profile.pop('trade_active');profile['relation']='severed';self.assertEqual(m.customs_preview(s)['annual_net'],0)
        profile['relation']='established';profile['treaties'][0]['status']='pending';self.assertEqual(m.customs_preview(s)['annual_net'],0)
        profile['trade_active']=True;self.assertGreater(m.customs_preview(s)['annual_net'],0)
        for n in s['countries']['조선']['nodes'].values():n['scores']['상업']=0
        self.assertEqual(m.customs_preview(s)['annual_net'],0)

    def test_quarterly_snapshot_partial_year_no_retroactivity_and_missing_record(self):
        s,node=self.state();s['quarter_index']=3;s['trade_facility_finance']['start_quarter']=3
        before=m.customs_preview(s)['annual_net'];m.accrue(s)
        with self.assertRaises(ValueError):m.accrue(s)
        s['quarter_index']=4;s['diplomacy_registry']['countries']['영국']['trade_active']=False
        for field in ('산업','기술'):s['countries']['조선']['nodes'][node]['scores'][field]*=4
        m.accrue(s);s['quarter_index']=5
        out=m.settle(s,5,{})
        self.assertEqual(out['customs_income'],before/4)
        self.assertEqual(out['facility']['total'],D('.25'))  # 3 baseline quarters + one doubled quarter
        self.assertFalse(s['trade_facility_finance']['accrual'])
        with self.assertRaises(ValueError):m.settle(s,5,{})

    def test_new_facility_usage_basis_and_state_validation(self):
        s,node=self.state();s['phase']='ready';s['quarter_index']=1
        project={'id':'new','status':'completed','choice':{'growth_targets':[],'project_spec':{'project_type':'construction','cash':{'base':'6'},
            'public_facility':{'facility_id':'new','name':'새 시설','state_share':'1','usage_basis':{'country':'조선','node_ids':[node],'fields':['상업']}}}}}
        e.register_public_facility(s,project)
        self.assertEqual(m.usage_multiplier(s,s['public_facilities']['new']),1)
        m.validate(s)
        bad=copy.deepcopy(s);bad['public_facilities']['new']['usage_model']['baseline_score']='0'
        with self.assertRaises(ValueError):m.validate(bad)

    def test_begin_settlement_integration_once_preserves_taxes_and_upkeep(self):
        s,node=self.state();base=copy.deepcopy(s);base.pop('trade_facility_finance');base['public_facilities']['workshop'].pop('usage_model')
        # First Q2: only current Q1 has occurred; earlier quarters predate activation.
        expected=m.customs_preview(s)['annual_net']/4;m.accrue(s);s['quarter_index']=1;base['quarter_index']=1
        a=e.begin_quarter(s);b=e.begin_quarter(base)
        self.assertEqual(a['cash']-b['cash'],expected)
        self.assertEqual(a['finance_reference']['gross'],b['finance_reference']['gross'])
        self.assertEqual(a['finance_reference']['upkeep'],b['finance_reference']['upkeep'])
        self.assertEqual(a['finance_reference']['customs_income'],expected)
        self.assertIn('관세 순수입',r.render_report(a))
        retry=copy.deepcopy(a);retry['phase']='ready'
        with self.assertRaises(ValueError):e.begin_quarter(retry)

    def test_close_hook_records_only_once_and_new_quarter_pays_it(self):
        from unittest.mock import patch
        s,node=self.state();opened=e.begin_quarter(s)
        with patch.object(e.SPECIAL,'expected_slots',return_value=0):closed=e.close_quarter(opened)
        self.assertEqual(closed['quarter_index'],1)
        self.assertIn('0',closed['trade_facility_finance']['accrual'])
        expected=closed['trade_facility_finance']['accrual']['0']['customs']
        paid=e.begin_quarter(closed)
        self.assertEqual(paid['finance_reference']['customs_income'],expected)
        self.assertFalse(paid['trade_facility_finance']['accrual'])

    def test_trade_growth_monotonic_bounded_and_does_not_include_facility_fees(self):
        s,node=self.state();before=m.customs_preview(s)['annual_net']
        s['public_facilities']['workshop']['base_construction_cost']='99999'
        self.assertEqual(m.customs_preview(s)['annual_net'],before)
        s['attitudes']['영국']=100
        after=m.customs_preview(s)
        self.assertGreater(after['annual_net'],before)
        self.assertLessEqual(sum(p['goods_trade'] for p in after['partners']),after['goods_capacity'])
        s['diplomacy_registry']['countries']['영국']['treaties']*=2
        self.assertEqual(m.customs_preview(s)['annual_net'],after['annual_net'])


if __name__=='__main__':unittest.main()

import copy
import unittest
from types import SimpleNamespace
from test_standard_runtime import e, reviews

w=e.dependency('사건생성절차')
api=SimpleNamespace(**vars(e))

class DeficitGenerationTests(unittest.TestCase):
    def choice(self):
        return {'mode':'immediate','cash_cost':'0','effects_by_grade':{g:[] for g in e.GRADES}}
    def test_all_three_numbers_reject_paid_choices(self):
        for n in (1,2,3):
            c=self.choice();c.update(number=n,cash_cost='1')
            with self.assertRaisesRegex(ValueError,'무료안'):
                w.validate_deficit_choice({'cash':'-1'},c,{'kind':'central'},api)
    def test_free_and_nonnegative_and_special_boundaries(self):
        c=self.choice();w.validate_deficit_choice({'cash':'-1'},c,{'kind':'regional'},api)
        c['cash_cost']='3'
        for cash in ('0','1'):w.validate_deficit_choice({'cash':cash},c,{'kind':'central'},api)
        w.validate_deficit_choice({'cash':'-1'},c,{'kind':'special'},api)
    def test_hidden_direct_spend_and_project_range_rejected(self):
        c=self.choice();c['effects_by_grade']['실패']=[{'kind':'cash','delta':'-1'}]
        with self.assertRaisesRegex(ValueError,'직접 현금'):w.validate_deficit_choice({'cash':'-1'},c,{'kind':'regional'},api)
        c=self.choice();c.update(mode='project',project_spec={'cash':{'min':'0','base':'0','max':'1'},'project_type':'objective'})
        with self.assertRaisesRegex(ValueError,'장기사업'):w.validate_deficit_choice({'cash':'-1'},c,{'kind':'regional'},api)
    def test_zero_cost_cannot_disguise_new_construction(self):
        c=self.choice();c.update(mode='project',project_spec={'cash':{'min':'0','base':'0','max':'0'},'project_type':'construction'})
        with self.assertRaisesRegex(ValueError,'시설 구축'):w.validate_deficit_choice({'cash':'-1'},c,{'kind':'central'},api)
    def test_publish_rejects_paid_alternative_atomically(self):
        from test_generation_stages import GenerationStages
        fixture=GenerationStages();s,sid=fixture.ready();payload=fixture.payload(s)
        s['cash']=e.num('-1');s['authorized_cash_floor']='-1';s['policy_competition_overdrafts']=[{'reason':'test'}]
        paid=next(k for k,v in e.COST_POLICY['immediate'].items() if e.num(v['cash'])>0)
        for number in (1,2,3):
            p=copy.deepcopy(payload)
            p['choices'][number-1]['cost_profile']=paid
            before=copy.deepcopy(s)
            with self.assertRaisesRegex(ValueError,'무료안'):e.publish_event(s,p)
            self.assertEqual(s,before)

    def test_facility_excluded_before_draw_without_mutating_input(self):
        s=e.begin_quarter(e.fresh_state('deficit-draw'));s=e.plan_quarter(s,reviews(s))
        s['cash']=e.num('-1');s['authorized_cash_floor']='-1';s['policy_competition_overdrafts']=[{'reason':'test'}]
        rows={k:{'eligible':k in ('growth','facility'),'reason':'시험','target':'시설','field_ids':w.OPPORTUNITY['effect_links'].get(k,[])} for k in w.OPPORTUNITY['weights']}
        before=copy.deepcopy(rows)
        out=w.draw_opportunity(s,{'slot_id':s['schedule'][0]['id'],'reviews':rows},api)
        self.assertEqual(out['schedule'][0]['opportunity_weights'],{'growth':50})
        self.assertFalse(out['schedule'][0]['opportunity_review']['facility']['eligible'])
        self.assertEqual(rows,before);self.assertEqual(out['draws'],s['draws'])

if __name__=='__main__':unittest.main()

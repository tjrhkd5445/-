import copy
import unittest
from unittest.mock import patch
from test_standard_runtime import e,reviews

class TwoTwoScheduleTests(unittest.TestCase):
    def fresh(self):return e.begin_quarter(e.fresh_state('two-two-slots'))
    def test_new_plan_keeps_four_slots_and_next_regions_rotate_by_two(self):
        s=self.fresh();before=copy.deepcopy(s);out=e.plan_quarter(s,reviews(s))
        self.assertEqual(s,before)
        self.assertEqual([x['kind'] for x in out['schedule']],['regional','regional','central','central'])
        self.assertEqual(out['rotation'],2)
        self.assertEqual(out['schedule_policy']['version'],2)
        self.assertEqual(e.SPECIAL.expected_slots(out),4)
        self.assertEqual(len(e.dependency('운영조회').plan_view(out)['next_regional_nodes']),2)
    def test_two_explicit_central_requests_fit_but_third_is_atomic_error(self):
        s=self.fresh();s['player_event_requests']=[{'id':'request-'+str(i),'target_quarter':0,'central_field_ids':[1,2,3]} for i in range(2)]
        out=e.plan_quarter(s,reviews(s));central=[x for x in out['schedule'] if x['kind']=='central']
        self.assertEqual(len(central),2);self.assertEqual(len({x['id'] for x in central}),2)
        s['player_event_requests'].append({'id':'third','target_quarter':0,'central_field_ids':[1,2,3]});before=copy.deepcopy(s)
        with self.assertRaisesRegex(ValueError,'슬롯 초과'):e.plan_quarter(s,reviews(s))
        self.assertEqual(s,before)
    def test_historical_events_fill_two_each_and_overflow_does_not_expand(self):
        s=self.fresh();nodes=list(s['countries']['조선']['nodes']);history=[];review=[]
        for kind in ['central','regional']:
            for i in range(3):
                ident=kind+str(i);history.append({'id':ident,'priority':i,'title':ident})
                review.append({'history_id':ident,'eligible':True,'reason':'가상 검수','slot':kind,'field_ids':[1,2,3],'node_id':None if kind=='central' else nodes[i]})
        with patch.object(e,'history_candidates',return_value=history):out=e.plan_quarter(s,review)
        self.assertEqual(sum(x['kind']=='regional' for x in out['schedule']),2)
        self.assertEqual(sum(x['kind']=='central' for x in out['schedule']),2)
        self.assertEqual(sum(x['decision']=='슬롯 초과·미편성·이월 없음' for x in out['history_review']),2)
    def test_existing_three_one_schedule_validates_without_migration(self):
        s=self.fresh();s['schedule']=[{'id':'old-'+str(i),'kind':'regional' if i<3 else 'central'} for i in range(4)]
        before=copy.deepcopy(s)
        self.assertEqual(e.SPECIAL.expected_slots(s),4)
        self.assertEqual(s,before)
        s['schedule_policy']={'version':2,'regional':2,'central':2}
        with self.assertRaisesRegex(ValueError,'편성 수'):e.SPECIAL.expected_slots(s)

if __name__=='__main__':unittest.main()

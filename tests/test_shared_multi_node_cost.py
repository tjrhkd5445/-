import copy
import unittest
from decimal import Decimal,localcontext
from test_standard_runtime import e,r,event_payload,open_planned


class SharedMultiNodeCostTests(unittest.TestCase):
    def payload(self,project=True):
        s=open_planned(e.fresh_state('shared-multi-node'))
        event=event_payload(s,s['schedule'][0],project=project,cost=6)
        c=event['choices'][0];base=c['growth_targets'][0]
        c['growth_targets']=[dict(base,node_id=n) for n in s['countries']['조선']['nodes']]
        return s,event

    def test_publication_charges_once_and_uses_total_duration(self):
        s,p=self.payload();original=copy.deepcopy(p['choices'][0])
        old=e.project_terms(original,'성공')
        out=e.publish_event(s,p);c=out['events'][p['id']]['choices'][0]
        self.assertEqual(c['growth_distribution']['version'],4)
        self.assertEqual(len(c['growth_targets']),1)
        self.assertEqual(e.project_terms(c,'성공'),(Decimal(6),old[1]//9))
        self.assertEqual(e.project_reward_duration(c,'성공'),e.project_reward_duration(original,'성공'))
        self.assertEqual(len(c['disclosure']['rows'][3]['growth']),9)
        self.assertIn('수혜거점 **9개**',r.event_block(out,out['events'][p['id']]))
        self.assertNotIn('참여거점',r.event_block(out,out['events'][p['id']]))
        self.assertNotIn('부정치 제거만',r.compact_effects(out,c))

    def test_growth_pool_is_split_once_and_conserves_total(self):
        s,p=self.payload(False);out=e.publish_event(s,p)
        c=out['events'][p['id']]['choices'][0]
        single=copy.deepcopy(c);single.pop('growth_distribution');single.pop('total_terms_version')
        base=copy.deepcopy(out)
        with localcontext() as ctx:
            ctx.prec=40
            e.apply_growth(out,c,'대성공','pooled',[],[])
            e.apply_growth(base,single,'대성공','single',[],[])
            self.assertEqual(sum(Decimal(x['annual_pp']) for x in out['effects']),sum(Decimal(x['annual_pp']) for x in base['effects']))
        self.assertEqual(len(out['effects']),9)
        self.assertEqual(out['draws'],base['draws'])

    def test_legacy_choice_costs_do_not_change_without_migration(self):
        s,p=self.payload();c=p['choices'][0]
        self.assertEqual(e.project_terms(c,'성공')[0],Decimal(54))
        self.assertNotIn('growth_distribution',c)

    def test_duplicate_nodes_are_rejected(self):
        s,p=self.payload();c=p['choices'][0]
        c['growth_targets'][1]=copy.deepcopy(c['growth_targets'][0])
        with self.assertRaisesRegex(ValueError,'중복'):e.publish_event(s,p)

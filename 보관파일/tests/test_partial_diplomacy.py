import copy
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from test_standard_runtime import e

m=e.dependency('외교사건');api=SimpleNamespace(**vars(e))

class PartialDiplomacyTests(unittest.TestCase):
    def setup_state(self):
        s=e.begin_quarter(e.fresh_state('partial-diplomacy'))
        s['diplomacy_registry']=m.initial_registry(s)
        s['attitudes']['청나라']=50
        s['diplomacy_registry']['countries']['청나라'].update(appeared=True,contact=True)
        s['schedule']=[{'id':'central','kind':'central','generation_version':2,'generation_stage':'awaiting_diplomacy','primary_field_id':104,'field_ids':[104],'core_effect':'diplomatic_attitude','core_target':'청나라'}]
        return s
    def activate(self,s):return m.activate(s,{'player_text':'구현된 외교 후보만 활성화'},api)
    def test_partial_activation_with_seven_pending_candidates(self):
        s=self.setup_state();out=self.activate(s)
        self.assertTrue(out['diplomacy_registry']['enabled'])
        h=out['diplomacy_registry']['history'][-1]
        self.assertEqual(len(h['ready_candidates']),22);self.assertEqual(len(h['excluded_candidates']),7)
        for key in ('schedule','draws','cash','results','projects'):self.assertEqual(out[key],s[key])
    def test_pending_candidates_excluded_before_country_draw(self):
        s=self.setup_state();s['attitudes']['청나라']=0
        v=m.candidates(s,'청나라','diplomatic_attitude')
        self.assertFalse(v['eligible'])
        self.assertTrue(any('미확정' in reason for row in v['excluded'] for reason in row['reasons']))
        s=self.activate(s);out=m.draw(s,{'slot_id':'central'},api)
        self.assertEqual(out['schedule'][0]['generation_stage'],'awaiting_player_decision')
        self.assertNotIn('diplomacy_selection',out['schedule'][0]);self.assertEqual(out['draws'],s['draws'])
    def test_ready_talks_draw_preserves_fixed_target_and_no_redraw(self):
        s=self.activate(self.setup_state());before=copy.deepcopy(s)
        out=m.draw(s,{'slot_id':'central'},api);slot=out['schedule'][0]
        self.assertEqual(slot['diplomacy_selection']['country'],'청나라')
        eligible={x['id'] for x in m.candidates(s,'청나라','diplomatic_attitude')['eligible']}
        self.assertIn(slot['diplomacy_selection']['candidate_id'],eligible)
        self.assertFalse(m.runtime_reasons(slot['diplomacy_selection']['rule']))
        self.assertEqual(slot['diplomacy_selection'],m.draw(s,{'slot_id':'central'},api)['schedule'][0]['diplomacy_selection'])
        self.assertEqual(slot['primary_field_id'],104);self.assertEqual(slot['core_effect'],'diplomatic_attitude')
        self.assertEqual(slot['generation_stage'],'awaiting_situation')
        self.assertEqual(s,before)
        with self.assertRaises(ValueError):m.draw(out,{'slot_id':'central'},api)
    def test_explicit_hold_blocks_even_after_activation(self):
        s=self.setup_state();s['schedule'][0]['player_hold']={'status':'pending','player_text':'잠시 보류'}
        out=self.activate(s);before=copy.deepcopy(out)
        with self.assertRaisesRegex(ValueError,'명시 보류'):m.draw(out,{'slot_id':'central'},api)
        self.assertEqual(out,before)
    def test_confirmed_label_cannot_bypass_missing_runtime(self):
        row=copy.deepcopy(next(x for x in m.RULE['candidates'] if x['id']=='war_outbreak'))
        row.update(resolution_status='confirmed',choice_attitude_effects={})
        self.assertTrue(m.runtime_reasons(row))
        row=copy.deepcopy(next(x for x in m.RULE['candidates'] if x['id']=='routine_talks'))
        row['cooperation_lifecycle_rule']='unknown'
        self.assertTrue(m.runtime_reasons(row))
    def test_no_ready_candidate_rejects_activation_atomically(self):
        s=self.setup_state();rule=copy.deepcopy(m.RULE)
        for row in rule['candidates']:row['resolution_status']='pending'
        with patch.object(m,'RULE',rule):
            with self.assertRaisesRegex(ValueError,'후보 없음'):self.activate(s)
        self.assertFalse(s['diplomacy_registry']['enabled'])
    def test_prepare_slot_does_not_hold_ready_diplomacy(self):
        s=self.activate(self.setup_state());slot=s['schedule'][0]
        slot.update(person_field_version=2,generation_stage='awaiting_situation')
        m.prepare_slot(s,slot)
        self.assertEqual(slot['generation_stage'],'awaiting_diplomacy')
        v=m.preview(s,'청나라');self.assertEqual(len(v['pending_candidates']),7)

if __name__=='__main__':unittest.main()

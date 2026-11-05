"""정치조정 효과의 양쪽 유형 진입과 구형 슬롯 보존을 격리 검증한다."""
import copy
import unittest
from unittest.mock import patch
import test_political_events as legacy
from test_standard_runtime import e
from types import SimpleNamespace

api=SimpleNamespace(**vars(e));g=e.dependency('사건생성절차');m=e.dependency('공통사건생성');r=e.dependency('인물분야');p=e.dependency('정치사건')

class PoliticalCoordinationTests(unittest.TestCase):
    def state(self):
        return r.activate(e.fresh_state('political-coordination-tests'),{'player_text':'격리 검증'},api)

    def draw(self,typ,kind='central',effect='political_coordination'):
        s=self.state()
        slot=dict(g.initial_slot(s['seed'],s['quarter_index'],'new-political',kind,False),
                  id='new-political',kind=kind,node_id=None,person_field_version=2,drawn_type=typ)
        reviews={key:dict(eligible=True,reason='실행 경로 검토',target='인사 참여와 집행 책임') for key in g.OPPORTUNITY['event_weights']}
        weights={key:int(key==effect) for key in g.OPPORTUNITY['event_weights']}
        draw_api=SimpleNamespace(**vars(api))
        draw_api.dependency=lambda name: g if name=='사건생성절차' else e.dependency(name)
        with patch.dict(g.OPPORTUNITY,{'event_weights':weights}):
            m.draw(s,slot,{'reviews':reviews},draw_api)
        return s,slot

    def test_both_types_and_scopes_become_single_field_free_actions(self):
        for typ in ('policy_competition','actual_opposition'):
            for kind in ('central','regional'):
                with self.subTest(typ=typ,kind=kind):
                    s,slot=self.draw(typ,kind)
                    self.assertEqual(slot['drawn_type'],typ)
                    self.assertEqual(slot['core_effect'],'political_coordination')
                    self.assertTrue(p.is_political(slot))
                    self.assertEqual(len(slot['field_ids']),1)
                    self.assertFalse(r.FIELDS[slot['field_ids'][0]].get('country'))
                    self.assertEqual(sum(s['choice_field_allocations'].values()),1)
                    self.assertEqual(s['choice_effect_event_allocations'],{'political_coordination':1})
                    self.assertNotIn('opponent_faction',slot)
                    self.assertNotIn('choice_factions',slot)
                    self.assertEqual(s.get('political_issues',{}),{})

    def test_prime_minister_no_longer_triggers_a_second_draw(self):
        s=self.state()
        for effect in ('growth','cash'):
            slot=dict(primary_field_id=101,political_event_version=1,political_coordination_version=1,
                      core_effect=effect,drawn_type='policy_competition')
            before=copy.deepcopy(slot);p.draw(s,slot)
            self.assertEqual(slot,before)

    def test_legacy_weights_and_existing_category_are_preserved(self):
        s=self.state();slot=dict(id='legacy',primary_field_id=101,political_event_version=1)
        self.assertIn('political_influence',m.weights_for(slot,g.OPPORTUNITY))
        self.assertNotIn('political_coordination',m.weights_for(slot,g.OPPORTUNITY))
        p.draw(s,slot);self.assertIn(slot['political_category'],('political','administrative'))
        self.assertEqual(r.FIELDS[101]['name'],'국무조정')
        self.assertEqual(r.capacity(s,'조선',101)['name'],'국무조정')

    def test_free_action_publish_and_resolve_both_types_without_forced_transfer(self):
        helper=legacy.PoliticalEventsTests();helper.setUp()
        for typ in ('policy_competition','actual_opposition'):
            s=helper.state(typ);slot=s['schedule'][0]
            slot.update(political_coordination_version=1,core_effect='political_coordination',core_target='인사 추천과 인계 책임')
            raw=helper.draft(s)
            if raw.get('opponent'): raw['opponent']['basis']['fields']=['행정','민심']
            s=helper.e.prepare_free_action(s,raw)
            draft=s['event_drafts'][0]
            self.assertEqual(draft['choices'],[])
            self.assertEqual(draft['political_coordination_version'],1)
            event=helper.completed(s,draft)
            event['choices'][0]['basis']['fields']=['행정','민심']
            s=helper.e.publish_event(s,event)
            before=copy.deepcopy(s['factions'])
            with patch.object(helper.e,'grade',return_value='성공'):
                out=helper.e.resolve_event(s,event['id'],1)
            self.assertEqual(out['factions'],before)
            self.assertEqual(out['events'][event['id']]['status'],'resolved')
            self.assertEqual(out['events'][event['id']]['type'],typ)
            self.assertEqual(out['events'][event['id']]['core_effect'],'political_coordination')

if __name__=='__main__':unittest.main()

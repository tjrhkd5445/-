import copy
import importlib.util
import unittest
from pathlib import Path

import test_standard_runtime as fixture


class FreeActionRepresentativeTests(unittest.TestCase):
    def setUp(self):
        path=Path(__file__).resolve().parents[1]/'새게임5'/'표준운영.py'
        spec=importlib.util.spec_from_file_location('free_representative_engine',path)
        self.e=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.e)
        self.api=self.e.SimpleNamespace(**vars(self.e))
        self.fields=self.e.dependency('인물분야')

    def payload(self):
        e=self.e
        s=self.fields.activate(e.fresh_state('free-representative'),{'player_text':'43분야'},self.api)
        s=e.begin_quarter(s)
        slot={'id':'free-representative','kind':'special','node_id':None,'field_ids':[117,102,118]}
        s['schedule']=[slot]
        event=fixture.event_payload(s,slot)
        event.update(type='policy_competition',free_action=True,free_action_version=2,
                     reporter_id=self.fields.FIELDS[117]['person_id'])
        event.pop('opponent')
        c=event['choices'][0];event['choices']=[c]
        c['proposer_id']=self.fields.FIELDS[102]['person_id']
        c['component_spec']['field_id']=117
        c['requirement']={'difficulty':'보통','reason':'인계와 독립 검증'}
        c['execution_by_grade']={g:'choice' for g in e.GRADES}
        draft=copy.deepcopy(event);draft['choices']=[]
        s=e.prepare_free_action(s,draft)
        return s,event

    def test_free_first_uses_selected_representative_and_action_capacity(self):
        s,event=self.payload();before=copy.deepcopy(s)
        out=self.e.publish_event(s,event);stored=out['events'][event['id']]
        self.assertNotEqual(stored['reporter_id'],stored['choices'][0]['proposer_id'])
        self.assertEqual(stored['bonuses']['1']['source_field_id'],117)
        self.assertIn('안동김씨파',stored['bonuses']['1']['parts'])
        self.assertNotIn('내무행정 역량',stored['bonuses']['1']['parts'])
        self.assertEqual(s,before)
        self.assertEqual(out['draws'],s['draws'])

    def test_regular_event_keeps_dedicated_proposer_restriction(self):
        s,event=self.payload();event.pop('free_action');event.pop('free_action_version')
        with self.assertRaisesRegex(ValueError,'범위|전담|자유행동 버전'):
            self.e.publish_event(s,event)

    def test_inactive_representative_is_rejected(self):
        s,event=self.payload()
        event['choices'][0]['proposer_id']=self.fields.FIELDS[142]['person_id']
        with self.assertRaisesRegex(ValueError,'대표 집행자'):
            self.e.publish_event(s,event)

    def test_out_of_scope_representative_and_source_are_rejected(self):
        s,event=self.payload()
        event['choices'][0]['proposer_id']=self.fields.FIELDS[118]['person_id']
        with self.assertRaisesRegex(ValueError,'대표 집행자'):
            self.e.publish_event(s,event)
        s,event=self.payload();event['choices'][0]['component_spec']['field_id']=118
        with self.assertRaisesRegex(ValueError,'범위'):
            self.e.publish_event(s,event)

    def test_uncontacted_foreign_representative_is_rejected(self):
        s,event=self.payload()
        event['choices'][0]['proposer_id']=self.fields.FIELDS[123]['person_id']
        with self.assertRaisesRegex(ValueError,'대표 집행자'):
            self.e.publish_event(s,event)

import copy
import unittest
from test_standard_runtime import e, r, event_payload, open_planned, basis


class FieldExperienceTests(unittest.TestCase):
    def setUp(self):
        self.s=open_planned(e.fresh_state('experience'))
        self.slot=self.s['schedule'][0]
        self.payload=event_payload(self.s,self.slot)
        self.c=self.payload['choices'][0]
        self.field=self.c['component_spec']['field_id']

    def register(self, key, grade='초성공', choice=None):
        return e.register_component(self.s,choice or self.c,grade,key,[])

    def bonus(self, field=None, review=None):
        b=basis(self.s,['행정','교육'],self.slot['field_ids'])
        b['modifier_reviews']=[]
        b['policy_id']=self.c['policy_id']
        if review:b['modifier_reviews'].append(review)
        return e.basis(self.s,b,self.slot['field_ids'],experience_field_ids=[self.field if field is None else field])['total']

    def test_unconditional_cumulative_and_no_duplicate(self):
        before=self.bonus()
        self.c['component_spec'].pop('condition')
        a=self.register('one');self.register('two');self.register('three','초실패')
        self.assertIsNone(a['condition']);self.assertEqual(a['kind'],'field_experience')
        self.assertEqual(self.bonus(),before+1)
        with self.assertRaises(ValueError):self.bonus(review={'id':a['id'],'applies':False,'reason':'임의 제외'})
        self.assertEqual(self.bonus(review={'id':a['id'],'applies':True,'reason':'같은 항목 중복 가산 방지'}),before+1)
        with self.assertRaises(ValueError):self.register('one')

    def test_outside_field_requires_explicit_review(self):
        other=self.slot['field_ids'][1]
        before=self.bonus(field=other);item=self.register('outside')
        self.assertEqual(self.bonus(field=other),before)
        with self.assertRaises(ValueError):self.bonus(field=other,review={'id':item['id'],'applies':True,'reason':'요청을 가정'})
        self.s=e.request_modifier(self.s,{'id':'player-1','policy_id':self.c['policy_id'],'modifier_id':item['id'],'country':'조선','player_text':'이 경험 보정을 적용해줘'})
        self.assertEqual(self.bonus(field=other,review={'id':item['id'],'request_id':'player-1','applies':True,'reason':'플레이어가 명시했고 관련성 인정'}),before+1)

    def test_publish_uses_each_choices_source_field(self):
        for c,f in zip(self.payload['choices'],self.slot['field_ids']):
            c['component_spec']['field_id']=f;c['component_spec'].pop('condition')
            c['action_field_id']=f
        before=e.publish_event(self.s,self.payload)
        self.register('source')
        after=e.publish_event(self.s,self.payload)
        a=before['events'][self.payload['id']]['bonuses'];b=after['events'][self.payload['id']]['bonuses']
        self.assertEqual([b[str(i)]['total']-a[str(i)]['total'] for i in [1,2,3]],[1,0,0])
        rendered=r.render_report(after)
        self.assertIn('초성공/초실패시 **',rendered)
        self.assertNotIn('후속 적용 조건',rendered)
        bad=copy.deepcopy(self.payload);bad['choices'][0]['action_field_id']=self.slot['field_ids'][1]
        with self.assertRaises(ValueError):e.publish_event(self.s,bad)

if __name__=='__main__':unittest.main()

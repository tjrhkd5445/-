import copy
import unittest
from test_standard_runtime import e,r,open_planned,event_payload

class ModifierCategories(unittest.TestCase):
    def test_each_category_registers_one_signed_component_and_same_capacity(self):
        for category in e.dependency('보정분류').LABELS:
            for grade,sign,prefix in [('초성공',1,'success'),('초실패',-1,'failure')]:
                with self.subTest(category=category,grade=grade):
                    s=open_planned(e.fresh_state('categories'));c=event_payload(s,s['schedule'][0])['choices'][0]
                    field=c['component_spec']['field_id'];before=s['field_capacities']['조선'][str(field)]['total']
                    c['component_spec'].update({prefix+'_category':category,prefix+'_basis':'실제 성과 또는 결함의 검증용 근거'})
                    original=copy.deepcopy(s);item=e.register_component(s,c,grade,'critical',[]);e.refresh_views(s)
                    self.assertEqual(item['category'],category);self.assertEqual(item['modifier'],sign)
                    self.assertEqual(s['field_capacities']['조선'][str(field)]['total'],before+sign)
                    self.assertEqual(len(s['modifiers']),len(original['modifiers'])+1)
                    for key in ('cash','countries','projects','people'):self.assertEqual(s[key],original[key])
                    self.assertIn(e.dependency('보정분류').LABELS[category],r.render_modifiers(s))
                    with self.assertRaises(ValueError):e.register_component(s,c,grade,'critical',[])
    def test_publication_rejects_unknown_category_or_missing_basis(self):
        s=open_planned(e.fresh_state('categories-validation'));p=event_payload(s,s['schedule'][0])
        for values in ({'success_category':'unknown'},{'failure_category':'institution'}):
            bad=copy.deepcopy(p);bad['choices'][0]['component_spec'].update(values)
            with self.assertRaises(ValueError):e.publish_event(s,bad)
        p['choices'][0]['component_spec'].update(success_category='institution',success_basis='감사 절차가 실제 정착됨')
        result=e.publish_event(s,p)
        self.assertIn('등록 종류: 초성공 제도',r.render_report(result))
    def test_legacy_defaults_to_experience_and_noncritical_registers_nothing(self):
        s=open_planned(e.fresh_state('legacy-category'));c=event_payload(s,s['schedule'][0])['choices'][0]
        before=len(s['modifiers'])
        self.assertIsNone(e.register_component(s,c,'대성공','noncritical',[]));self.assertEqual(len(s['modifiers']),before)
        item=e.register_component(s,c,'초성공','legacy',[])
        self.assertEqual(item['category'],'experience');self.assertEqual(item['kind'],'field_experience')

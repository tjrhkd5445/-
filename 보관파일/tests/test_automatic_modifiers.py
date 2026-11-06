import copy
import unittest
from test_standard_runtime import e, open_planned


class AutomaticModifierTests(unittest.TestCase):
    def setUp(self):
        self.s=open_planned(e.fresh_state('automatic-modifiers'))
        self.b={'country':'조선','fields':['기술','교육'],'attitude_countries':[],'modifier_reviews':[],'policy_id':'choice-2'}

    def bonus(self, field, b=None):
        return e.basis(self.s,self.b if b is None else b,[14,28,16],experience_field_ids=[field])

    def test_exact_expected_connection_for_three_example_choices(self):
        # 기술+교육 = 2+2. Fields 28/16 have no initial components; field14 has exactly +1.
        self.assertEqual(self.bonus(14)['total'],5)
        self.assertEqual(self.bonus(14)['automatic_modifier_ids'],['joseon1836-modifier-06'])
        for field in [28,16]:
            self.assertEqual(self.bonus(field)['total'],4)
            self.assertEqual(self.bonus(field)['automatic_modifier_ids'],[])
            self.assertEqual(self.bonus(field)['excluded'],[])

    def test_both_signs_and_experience_are_automatic_regardless_of_condition(self):
        for ident,value in [('positive',1),('negative',-1),('experience',1)]:
            self.s['modifiers'].append({'id':ident,'field_id':28,'name':'같은이름','modifier':value,'kind':'field_experience' if ident=='experience' else 'situation','condition':'적용하지말라는임의조건'})
        e.refresh_views(self.s)
        actual=self.bonus(28)
        self.assertEqual(actual['total'],5)
        self.assertEqual(actual['automatic_modifier_ids'],['experience','negative','positive'])
        self.assertEqual(actual['applied_modifier_ids'],['experience','negative','positive'])
        bad=copy.deepcopy(self.b);bad['modifier_reviews']=[{'id':'negative','applies':False,'reason':'부정 보정을 임의 제외'}]
        with self.assertRaises(ValueError):self.bonus(28,bad)
        bad['modifier_reviews'][0]['applies']=True
        with self.assertRaises(ValueError):self.bonus(28,bad)
        self.assertEqual(self.bonus(28)['total'],5)

    def test_outside_request_is_bound_to_field_policy_and_country(self):
        b=copy.deepcopy(self.b)
        b['capacity_reviews']=[{'field_id':14,'applies':True,'reason':'관련성 인정','request_id':'req-1'}]
        with self.assertRaises(ValueError):self.bonus(28,b)
        request={'id':'req-1','policy_id':'choice-2','field_id':14,'country':'조선','player_text':'공공협의·의견수렴 역량으로 의견을 듣는다'}
        self.s=e.request_modifier(self.s,request)
        self.assertEqual(self.bonus(28,b)['total'],5)
        self.assertEqual(self.bonus(14,b)['total'],5)  # 기본 출처와 중복 가산하지 않는다.
        for key,value in [('policy_id','choice-3'),('country','일본')]:
            wrong=copy.deepcopy(b);wrong[key]=value
            with self.assertRaises(ValueError):self.bonus(28,wrong)
        with self.assertRaises(ValueError):e.request_modifier(self.s,request)
        legacy=dict(request,id='legacy',modifier_id='joseon1836-modifier-06')
        with self.assertRaises(ValueError):e.request_modifier(self.s,legacy)
        self.s['modifiers'].append({'id':'foreign','field_id':28,'country':'일본','name':'외국경험','modifier':1})
        e.refresh_views(self.s)
        self.assertNotIn('foreign',self.bonus(28)['applied_modifier_ids'])

if __name__=='__main__':unittest.main()

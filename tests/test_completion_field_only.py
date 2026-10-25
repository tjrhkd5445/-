import copy
import unittest
from test_standard_runtime import e,r,open_planned,event_payload

class CompletionFieldOnlyTests(unittest.TestCase):
    def project(self):
        s=open_planned(e.fresh_state('field-only-completion'))
        p=event_payload(s,s['schedule'][0],project=True,cost=2)
        p['choices'][0]['project_spec']['completion_dc']=11
        field=p['choices'][0]['component_spec']['field_id']
        s['modifiers']=[m for m in s['modifiers'] if m['field_id']!=field]
        e.refresh_views(s)
        s=e.publish_event(s,p);s=e.resolve_event(s,p['id'],1)
        ident=next(iter(s['projects']));s['projects'][ident]['due']=s['quarter_index']
        field=s['projects'][ident]['choice']['component_spec']['field_id']
        s['modifiers']=[m for m in s['modifiers'] if m['field_id']!=field]
        return s,ident,field

    def test_national_faction_attitude_do_not_affect_frozen_completion(self):
        s,ident,field=self.project();strong=copy.deepcopy(s)
        for node in strong['countries']['조선']['nodes'].values():node['scores']={f:1000000 for f in node['scores']}
        strong['countries']['조선']['central']['왕권']=1000000
        strong['factions']={k:1000000 for k in strong['factions']}
        strong['attitudes']={k:100 for k in strong['attitudes']}
        e.refresh_views(strong)
        a=e.complete_project(s,ident,condition_met=True,reason='검증용 인수 완료')
        b=e.complete_project(strong,ident,condition_met=True,reason='검증용 인수 완료')
        for key in ['die','final','margin','grade']:self.assertEqual(a['results'][-1][key],b['results'][-1][key])
        result=b['results'][-1];self.assertEqual(result['bonus']['total'],0)
        self.assertEqual(result['final'],result['die']);self.assertNotEqual(result['grade'],'초성공')

    def test_capacity_changes_after_start_do_not_replace_snapshot(self):
        s,ident,field=self.project()
        for ident2,value in [('plus1',1),('plus2',1),('minus',-1)]:s['modifiers'].append({'id':ident2,'name':'같은경험명','field_id':field,'modifier':value,'kind':'field_experience'})
        other=next(f for f in e.LINKS.FIELDS if f!=field)
        s['modifiers'].append({'id':'outside','name':'분야밖','field_id':other,'modifier':99})
        snapshot=copy.deepcopy(s['projects'][ident]['completion_bonus'])
        e.refresh_views(s)
        result=e.complete_project(s,ident,condition_met=True,reason='검증용 완료')['results'][-1]
        self.assertEqual(result['bonus'],snapshot)
        self.assertEqual(result['final'],result['die']+snapshot['total'])
        self.assertEqual(snapshot['total'],0)
        self.assertIn('완료 보정:',r.result_block(result,s))

    def test_migration_preserves_paid_duration_dc_and_draws(self):
        s,ident,field=self.project();s.pop('completion_rule_version')
        e.refresh_views(s)
        p=s['projects'][ident];p['completion_bonus']={'parts':{'국정+파벌':222},'total':222}
        p['choice']['project_spec']['completion_basis']={'fields':['기술','교육']}
        before=copy.deepcopy(s);updated=e.activate_completion_rule(s)
        for key in ['cash','countries','quarter_index','draws','results']:self.assertEqual(updated[key],before[key])
        for key in ['paid','duration','due','started','completion_dc']:self.assertEqual(updated['projects'][ident][key],p[key])
        self.assertEqual(updated['projects'][ident]['completion_bonus']['total'],0)
        self.assertEqual(updated['projects'][ident]['rule_migrations'][-1]['previous']['bonus']['total'],222)
        with self.assertRaises(ValueError):e.activate_completion_rule(updated)

    def test_invalid_snapshot_is_rejected_without_drawing(self):
        for bonus in ({'parts':{'기타':999},'total':999},
                      {'rule':'start-capacities','parts':{'기타':1},'total':999}):
            s,ident,field=self.project()
            s['projects'][ident]['completion_bonus']=bonus
            before=copy.deepcopy(s)
            with self.assertRaises(ValueError):e.complete_project(s,ident,condition_met=True,reason='검증용 완료')
            self.assertEqual(s,before)

    def test_manual_completion_basis_is_rejected(self):
        s=open_planned(e.fresh_state('bad-completion-input'));p=event_payload(s,s['schedule'][0],project=True,cost=2)
        p['choices'][0]['project_spec']['completion_basis']={'fields':['기술','교육'],'total':100}
        with self.assertRaises(ValueError):e.publish_event(s,p)

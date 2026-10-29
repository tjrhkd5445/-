import copy
import unittest
from test_standard_runtime import e

m=e.dependency('인물분야')

class InitialTreatyFieldTests(unittest.TestCase):
    def setup_event(self):
        s=e.fresh_state('initial-field');s['person_field_version']=2
        s['diplomacy_registry']={'countries':{'러시아':{'appeared':True,'contact':True}}}
        c={'proposer_id':m.FIELDS[104]['person_id'],'component_spec':{'field_id':104},'mode':'project','project_spec':{'project_type':'objective'},'cooperation_spec':{'initial_relation':True,'country':'러시아'}}
        return s,{'field_ids':[104,125,119],'reporter_id':m.FIELDS[104]['person_id'],'choices':[c]}
    def test_initial_special_preserves_foreign_field_without_attitude(self):
        s,event=self.setup_event();before=copy.deepcopy(s)
        m.validate_event(s,event,{'kind':'special'})
        self.assertEqual(s,before);self.assertNotIn('러시아',s['attitudes'])
        self.assertNotIn(125,m.pool(s,'central'))
    def test_ordinary_or_no_contact_or_unrelated_country_rejected(self):
        for failure in ('ordinary','contact','country','immediate'):
            s,event=self.setup_event();slot={'kind':'special'}
            if failure=='ordinary':slot['kind']='central'
            if failure=='contact':s['diplomacy_registry']['countries']['러시아']['contact']=None
            if failure=='country':event['choices'][0]['cooperation_spec']['country']='영국'
            if failure=='immediate':event['choices'][0]['mode']='immediate'
            with self.assertRaises(ValueError):m.validate_event(s,event,slot)

if __name__=='__main__':unittest.main()

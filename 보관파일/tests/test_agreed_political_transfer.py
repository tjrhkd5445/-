import importlib.util
from pathlib import Path
from decimal import Decimal
from types import SimpleNamespace
import copy
import unittest

ROOT = Path(__file__).resolve().parents[1] / '새게임5'
spec = importlib.util.spec_from_file_location('agreed_transfer_test', ROOT / '합의정치이전.py')
module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)


def load_module(name):
    spec = importlib.util.spec_from_file_location('test_' + name, ROOT / (name + '.py'))
    result = importlib.util.module_from_spec(spec); spec.loader.exec_module(result); return result


class AgreedPoliticalTransferTests(unittest.TestCase):
    def fixture(self, draw=1):
        state = {'factions': {'왕권파': Decimal(76), '안동김씨파': Decimal(9), '풍양조씨파': Decimal(15)}, 'people': {'rep': {'faction': '왕권파'}}}
        choice = {'number': 1, 'mode': 'immediate', 'proposer_id': 'rep', 'cost_profile': '표준유료', 'growth_targets': [], 'effect_review': {'primary': 'political_influence'}, 'effects_by_grade': {g: [] for g in ('성공','대성공','초성공','실패','대실패','초실패')}}
        event = {'id': 'test', 'type': 'policy_competition', 'free_action': True, 'choices': [choice], 'agreed_political_transfer': {'version': 1, 'receiver': '왕권파', 'donors': ['안동김씨파','풍양조씨파'], 'agreement': '평가·재심 합의', 'transfer_basis': '실무진의 실제 발언권', 'player_text': '총량 반분'}}
        calls = []
        def require(ok, msg):
            if not ok: raise ValueError(msg)
        def roll(s, key, sides):
            calls.append((key,sides)); return min(draw,sides)
        api = SimpleNamespace(dependency=lambda name: load_module(name), require=require, text=lambda s:isinstance(s,str) and bool(s.strip()), num=lambda v:Decimal(str(v)), roll=roll, SUCCESS=('성공','대성공','초성공'))
        return state, event, choice, api, calls

    def test_single_total_split_conservation_and_shortage(self):
        state,event,choice,api,calls = self.fixture(3)
        changes=[];module.apply(state,event,choice,'초성공',changes,api)
        self.assertEqual(state['factions'], {'왕권파':82,'안동김씨파':6,'풍양조씨파':12})
        self.assertEqual(len(calls),1)
        self.assertEqual(sum(state['factions'].values()),100)
        state,event,choice,api,calls = self.fixture(3)
        state['factions']['안동김씨파']=Decimal('.5')
        total=sum(state['factions'].values())
        module.apply(state,event,choice,'초성공',[],api)
        self.assertEqual(state['factions']['안동김씨파'],0)
        self.assertEqual(state['factions']['풍양조씨파'],12)
        self.assertEqual(sum(state['factions'].values()),total)

    def test_failure_keeps_agreement_and_has_no_transfer_or_roll(self):
        state,event,choice,api,calls = self.fixture()
        before=copy.deepcopy(state);changes=[]
        module.apply(state,event,choice,'초실패',changes,api)
        self.assertEqual(state,before);self.assertEqual(changes,[]);self.assertEqual(calls,[])
        event['agreed_political_transfer']['donors']=['安','安']
        with self.assertRaises(ValueError):module.validate(state,event,api)

    def test_version2_weighted_multiple_donors_and_generic_disclosure(self):
        state,event,choice,api,calls = self.fixture(3)
        state['factions']['새파벌'] = Decimal(10)
        event['agreed_political_transfer'].update(version=2, donors={'안동김씨파':1,'풍양조씨파':2,'새파벌':3})
        changes=[];module.apply(state,event,choice,'초성공',changes,api)
        self.assertEqual([row['amount'] for row in changes],[1,2,3])
        self.assertEqual(len(calls),1)
        self.assertEqual(choice['agreed_political_reward']['version'],2)
        text=module.disclosure(choice)
        self.assertIn('새파벌 가중치 3',text)
        self.assertIn('또는 +4.00',text)
        self.assertNotIn('~',text)


if __name__ == '__main__': unittest.main()

"""승인 재정 규칙의 현금 보존·병목·전쟁 종료 우선순위를 검증한다."""
import importlib.util
import json
from decimal import Decimal as D
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('new_finance', ROOT/'새게임5/정산계산.py')
f = importlib.util.module_from_spec(spec)
spec.loader.exec_module(f)


class FinanceTests(unittest.TestCase):
    def war(self, **changes):
        args = dict(cash=20, payment='0.25', personnel=30000,
                    ships={'슬루프': 40}, endurance=100)
        args.update(changes)
        return f.war_quarter(**args)

    def test_approved_starting_budget(self):
        v = f.preview(population_calculation=False)
        self.assertEqual((v['opening_cash'], v['annual_gross_tax'], v['annual_upkeep'], v['annual_net_income']),
                         (20, D('13.95'), D('4.15'), D('9.8')))
        config = json.loads((ROOT/'새게임5/1836조선재정추정.json').read_text())
        self.assertEqual(D(str(config['initial_calculation']['annual_operating_cost_estimate'])), v['annual_upkeep'])
        self.assertEqual(D(str(config['initial_calculation']['annual_net_income_estimate'])), D('9.8'))

    def test_tax_bottlenecks_are_local(self):
        nodes = [dict(name='부유하지만 징수 부족', scores={'농림수산': 500, '산업': 0, '상업': 0, '재정': 20}),
                 dict(name='징수 여유만 있음', scores={'농림수산': 0, '산업': 0, '상업': 0, '재정': 500})]
        self.assertEqual(f.annual_tax(nodes), 1)
        with self.assertRaises(ValueError):
            f.annual_tax(nodes+nodes)

    def test_upkeep_charges_owned_ships_and_no_division_double_count(self):
        self.assertEqual(f.annual_upkeep(60000, {'슬루프': 100}, 390), D('4.15'))
        self.assertEqual(f.annual_upkeep(60000, {'슬루프': 70}, 390), D('3.85'))
        self.assertEqual(f.military_annual_cost(0, {'프리깃':100,'전열함':100}), 11)

    def test_full_half_and_unfunded(self):
        for payment, loss in [('0.25', 5), ('0.125', D('7.5')), (0, 10)]:
            r = self.war(payment=payment)
            self.assertEqual(r['quarterly_loss'], loss)
            self.assertEqual(r['cash_after']+r['paid'], 20)
            self.assertEqual(r['shortfall']+r['paid'], r['required'])
            self.assertEqual(r['endurance_after'], 100-loss)

    def test_no_free_endurance_recovery_or_debt(self):
        for changes in [dict(payment=1), dict(cash='0.2'), dict(payment=-1), dict(cash=-1)]:
            with self.assertRaises(ValueError):
                self.war(**changes)
        r = self.war(cash=0,payment=0)
        self.assertEqual(r['cash_after'], 0)
        self.assertEqual(r['endurance_after'], 90)

    def test_no_forces_means_no_shortfall_but_clock_runs(self):
        r = self.war(personnel=0,ships={},payment=0)
        self.assertEqual((r['required'], r['shortfall_rate'], r['quarterly_loss']), (0,0,5))

    def test_battle_defeat_precedes_goal_completion(self):
        r = self.war(endurance=2,battle_loss=2,final_goal_completed=True)
        self.assertEqual((r['endurance_after'],r['result']), (0,'방어자 승리'))

    def test_goal_completion_exempts_clock_not_cash(self):
        r = self.war(endurance=8,battle_loss=1,final_goal_completed=True)
        self.assertEqual((r['endurance_after'],r['quarterly_loss'],r['result']), (7,0,'공격자 승리'))
        self.assertEqual(r['cash_after'],D('19.75'))

    def test_defender_does_not_invent_endurance_rule(self):
        r = self.war(side='defender',endurance=None)
        self.assertIsNone(r['endurance_after'])
        self.assertEqual(r['cash_after'],D('19.75'))
        with self.assertRaises(ValueError):
            self.war(side='defender')

    def test_invalid_and_future_forces_are_rejected(self):
        for changes in [dict(personnel='NaN'),dict(personnel=True),dict(personnel='1.5'),
                        dict(ships={'구축함':1}),dict(ships={'슬루프':-1})]:
            with self.assertRaises(ValueError):
                self.war(**changes)

    def test_budget_scaling_has_no_fixed_cap(self):
        self.assertEqual(f.military_annual_cost(2000000,{}),40)
        self.assertEqual(f.annual_upkeep(0,{},40000),200)


if __name__ == '__main__':
    unittest.main()

import importlib.util
from pathlib import Path
from decimal import Decimal
import unittest

spec = importlib.util.spec_from_file_location('faction_transfer_test', Path(__file__).resolve().parents[1] / '새게임5/파벌이전.py')
module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)


class FactionTransferTests(unittest.TestCase):
    def test_arbitrary_count_equal_and_weighted(self):
        factions = {'수혜': 10, '가': 10, '나': 10, '다': 10, '라': 10}
        equal = module.allocate(factions, '수혜', ['라','다','나','가'], 2)
        self.assertEqual(equal['amounts'], dict.fromkeys(['가','나','다','라'], Decimal('.50')))
        weighted = module.allocate(factions, '수혜', {'가': 1, '나': 2, '다': 3}, 6)
        self.assertEqual(weighted['amounts'], {'가': 1, '나': 2, '다': 3})
        self.assertEqual(factions['수혜'],10)  # 계획만 반환하고 원본은 변경하지 않는다.

    def test_remainders_are_conserved_and_order_independent(self):
        factions = {'수혜': 0, '가': 10, '나': 10, '다': 10}
        a = module.allocate(factions, '수혜', ['가','나','다'], '2.009')
        b = module.allocate(factions, '수혜', ['다','가','나'], '2.009')
        self.assertEqual(a['amounts'], b['amounts'])
        self.assertEqual(a['actual_total'], Decimal('2.00'))
        self.assertEqual(a['amounts'], {'가':Decimal('.67'),'나':Decimal('.67'),'다':Decimal('.66')})

    def test_shortage_not_reassigned_and_invalid_inputs_rejected(self):
        factions = {'수혜': 0, '가': Decimal('.25'), '나': 10}
        result = module.allocate(factions, '수혜', ['가','나'], 2)
        self.assertEqual(result['amounts'], {'가':Decimal('.25'),'나':1})
        self.assertEqual(result['actual_total'], Decimal('1.25'))
        for donors in ([], ['가','가'], ['수혜'], ['미등록'], {'가':0}, {'가':-1}, {'가':'NaN'}, {'가':True}):
            with self.subTest(donors=donors), self.assertRaises(ValueError):
                module.allocate(factions,'수혜',donors,2)
        for total in (-1,'Infinity','NaN',True):
            with self.subTest(total=total), self.assertRaises(ValueError):
                module.allocate(factions,'수혜',['가'],total)


if __name__ == '__main__': unittest.main()

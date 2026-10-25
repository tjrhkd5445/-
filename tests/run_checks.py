"""현재 게임 검사 묶음. 과거/참고용 테스트는 자동 포함하지 않는다."""
import argparse
from pathlib import Path
import subprocess
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
DATA_MODULES={'test_history_registry','test_overseas_aggregation'}
DATA_METHODS={
    'test_growth_rewards.RewardTests.test_foreign_rate_reconstructs_common_sample_not_territory_acquisition',
    'test_central_growth.CentralGrowthTests.test_foreign_calibration_reconstructs_reference',
}


def flatten(suite):
    for item in suite:
        if isinstance(item,unittest.TestSuite):yield from flatten(item)
        else:yield item


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--group',choices=('runtime','data','all'),default='runtime')
    parser.add_argument('--directory',choices=('tests','새게임5/tests'),help=argparse.SUPPRESS)
    args=parser.parse_args()
    if args.directory is None:
        result=0
        for directory in ('tests','새게임5/tests'):
            if not (ROOT/directory).exists():continue
            result=max(result,subprocess.run([sys.executable,str(Path(__file__).resolve()),'--group',args.group,'--directory',directory],cwd=ROOT).returncode)
        return result
    suite=unittest.defaultTestLoader.discover(str(ROOT/args.directory),pattern='test_*.py')
    selected=[]
    for test in flatten(suite):
        ident=test.id();is_data=ident.split('.')[0] in DATA_MODULES or ident in DATA_METHODS
        if args.group=='all' or (args.group=='data')==is_data:selected.append(test)
    print(f'{args.directory}: {args.group} ({len(selected)} tests)',flush=True)
    return 0 if unittest.TextTestRunner(verbosity=1).run(unittest.TestSuite(selected)).wasSuccessful() else 1


if __name__=='__main__':sys.exit(main())

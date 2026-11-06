"""원장/보고 검수와 분리된 GitHub 백업 완료 게이트. 파일 변경·판정 재실행 없음."""
import subprocess
from pathlib import Path


class BackupIncomplete(RuntimeError):
    pass


def _git(root,*args):
    try:
        result=subprocess.run(['git','-C',str(root),*args],capture_output=True,text=True,timeout=20)
    except (OSError,subprocess.TimeoutExpired) as exc:
        raise BackupIncomplete('로컬 저장 상태와 별개로 원격 백업 검수 미완료: Git 실행 실패 또는 시간 초과') from exc
    if result.returncode:
        # Git 오류 원문에는 인증정보가 있는 원격주소가 포함될 수 있어 출력하지 않는다.
        raise BackupIncomplete('로컬 저장 상태와 별개로 원격 백업 검수 미완료: Git 명령 실패 ('+args[0]+')')
    return result.stdout.strip()


def verify(root,remote='origin'):
    root=Path(root).resolve()
    repo=Path(_git(root,'rev-parse','--show-toplevel'))
    def local_snapshot():
        branch=_git(repo,'symbolic-ref','--quiet','--short','HEAD')
        head=_git(repo,'rev-parse','HEAD')
        # 왕실.md는 상태 확인·해시·백업 검수에서도 제외한다.
        dirty=_git(repo,'status','--porcelain=v1','--untracked-files=all','--','.',':(exclude)**/왕실.md',':(exclude)왕실.md')
        if dirty:
            raise BackupIncomplete('로컬 저장 완료·원격 백업 미완료: 커밋되지 않은 변경 파일이 있습니다. 판정을 재실행하지 말고 커밋·푸시 후 backup_verify를 재실행하세요.')
        return branch,head
    branch,head=local_snapshot()
    ref='refs/heads/'+branch
    result=_git(repo,'ls-remote','--exit-code',remote,ref)
    matches=[line.split() for line in result.splitlines() if line.split()[-1:]==[ref]]
    if len(matches)!=1 or matches[0][0]!=head:
        raise BackupIncomplete('로컬 저장 완료·원격 백업 미완료: 원격 현재 브랜치와 로컬 HEAD가 일치하지 않습니다. 푸시 후 backup_verify만 재실행하세요.')
    if local_snapshot()!=(branch,head):
        raise BackupIncomplete('원격 확인 중 로컬 브랜치/커밋 변경·백업 재검수 필요')
    return {'status':'원격 백업 검수 통과','remote':remote,'branch':branch,'commit':head,'uncommitted_changes':False,'remote_head_matches':True}

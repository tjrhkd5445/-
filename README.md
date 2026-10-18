# 대한제국 운영 게임 — 대화 기반 복구본

현재246턴(1931년2분기) 완료 상태입니다. 원본과 동일한 복원이 아니며 일부 이력·산식·이미지는 미복구입니다.247턴은 진행하지 않았습니다.

- [복구 현황](outputs/현재%20사용%20폴더/복구현황.md)
- [점수표](outputs/현재%20사용%20폴더/점수표.md)
- [최종 규칙](outputs/현재%20사용%20폴더/규정집.md)
- [규정 대조](outputs/현재%20사용%20폴더/규정변경대조.json)
- [구현 범위](코드색인.md)

```bash
python3 outputs/턴처리.py status
python3 outputs/턴처리.py report
python3 outputs/진행조회.py --stage start
python3 outputs/경량검수.py --stage recovery
python3 -m unittest discover -s tests -v
```

outputs/현재 사용 폴더/판정기준.json이 단일 원장입니다. 종전경로는 같은 파일로 연결합니다.163턴 원본과 당시 문서/PS1은 보관 자료에 보존했습니다. 이미지 생성/교체는 하지 않았습니다. 로컬 복구는 GitHub 원격 저장과 별개입니다.

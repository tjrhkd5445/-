"""정본을 복사하지 않고 요청한 인물·용도의 항목만 출력한다. 저장·캐시 파일 없음."""
import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("이름", nargs="*")
    parser.add_argument("--용도", choices=["역할극", "판정"], default="역할극")
    parser.add_argument("--공통", action="store_true", help="공통 규칙만 조회")
    parser.add_argument("--비공개", action="store_true", help="해당 인물의 GM 전용 판단도 조회")
    parser.add_argument("--미등록", action="store_true", help="사용자 명시 요청 작업에서만 미등록 초안을 선택")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    source_root = root.parent / "미등록인물" if args.미등록 else root
    data = json.loads((source_root / "역할극설정.json").read_text(encoding="utf-8"))
    people = {p["이름"]: p for p in data["인물"]}
    unknown = [name for name in args.이름 if name not in people]
    if unknown:
        parser.error("등록되지 않은 이름: " + ", ".join(unknown))
    if not args.이름 and not args.공통:
        parser.error("정확한 인물 이름 또는 --공통을 지정하세요.")
    result = {}
    if args.미등록:
        result["자료 범위"] = "미등록 참조용 초안. 정식 등록·임명·등장·현재 게임 적용이 아니다."
    if args.공통:
        result["공통"] = {k: v for k, v in data.items() if k != "인물"}
    if args.이름:
        result["인물"] = []
        private = {}
        if args.비공개:
            private_path = (source_root if args.미등록 else root.parent) / "인물_비공개_판단_기준.md"
            source = private_path.read_text(encoding="utf-8")
            for block in source.split("\n## ")[1:]:
                name, _, body = block.partition("\n")
                private[name] = body.strip()
        for name in dict.fromkeys(args.이름):
            person = people[name]
            state = person["현재설정"]
            item = {"이름": name, "현재직책": person["현재직책"]}
            keys = (["등장 상태", "능력치", "특기"] if args.용도 == "판정" else
                    ["초상화", "등장 상태", "소속", "지지기반", "반대 조건",
                     "성격·대응 방식", "말씨·감정"])
            item.update({key: state[key] for key in keys})
            if args.용도 == "역할극":
                if "담당직무" in person:
                    item["담당직무"] = person["담당직무"]
                if "담당 업무·현재 쟁점" in state:
                    item["담당 업무·현재 쟁점"] = state["담당 업무·현재 쟁점"]
                if "왕에 대한 태도" in state:
                    item["왕에 대한 태도"] = state["왕에 대한 태도"]
            if "제한" in person:
                item["제한"] = person["제한"]
            if args.비공개:
                if name not in private:
                    parser.error("비공개 판단 항목 누락: " + name)
                item["GM 전용 판단"] = private[name]
            result["인물"].append(item)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

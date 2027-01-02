"""새게임8 인물 정본 조회."""
import argparse
import json
from pathlib import Path

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("이름", nargs="*")
    parser.add_argument("--직책", action="append", default=[])
    parser.add_argument("--용도", choices=["역할극", "판정"], default="역할극")
    parser.add_argument("--공개", action="store_true")
    args = parser.parse_args()
    if not args.이름 and not args.직책:
        parser.error("이름 또는 --직책을 지정하세요.")
    root = Path(__file__).parent
    factions = ["왕권파", "경제파", "보수파", "개혁파", "민생파", "해외파", "무소속", "초당파"]
    index = json.loads((root / "인명_파벌_색인.json").read_text(encoding="utf-8"))["인물"]
    selected = {p["소속"] if p["소속"] in factions else "외국공사" for p in index if p["이름"] in args.이름}
    if args.직책:
        selected = set(factions + ["외국공사"])
    people = [p for f in sorted(selected) for p in json.loads((root / (f + ".json")).read_text(encoding="utf-8"))["인물"]]
    result = []
    for query, key in [(q, "이름") for q in args.이름] + [(q, "현재직책") for q in args.직책]:
        matches = [p for p in people if p[key] == query]
        if not matches:
            parser.error(f"등록되지 않은 {key}: {query}")
        for p in matches:
            if p in result:
                continue
            result.append(p)
    if args.공개:
        keys = ["이름", "현재직책", "중추원 의원", "소속"]
    elif args.용도 == "판정":
        keys = ["이름", "현재직책", "능력치", "특기"]
    else:
        keys = None
    if keys:
        result = [{**{k: p[k] for k in keys}, **({"파벌 수장": True} if args.공개 and p.get("파벌 수장") else {})} for p in result]
    print(json.dumps({"인물": result}, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()

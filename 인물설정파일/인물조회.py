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
    people = json.loads(Path(__file__).with_name("역할극설정.json").read_text(encoding="utf-8"))["인물"]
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
        result = [{k: p[k] for k in keys} for p in result]
    print(json.dumps({"인물": result}, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()

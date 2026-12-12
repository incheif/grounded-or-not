"""Check whether individual answer statements match a policy."""

import argparse
import json
import re
from pathlib import Path

from semantic import load_local_matcher


ROOT = Path(__file__).resolve().parent
BULLET = re.compile(r"^[ \t]*(?:[-*•]|\d+[.)])[ \t]+", re.MULTILINE)
MARKDOWN_HEADING = re.compile(r"^[ \t]{0,3}#{1,6}[ \t]+[^\n]*", re.MULTILINE)
STATEMENT_BREAK = re.compile(r"(?<=[.!?])\s+|\n[ \t]*\n")


def split_statements(text: str, *, ignore_headings: bool = False) -> list[str]:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if ignore_headings:
        text = MARKDOWN_HEADING.sub("\n\n", text)
    text = BULLET.sub("\n\n", text)
    return [part.strip() for part in STATEMENT_BREAK.split(text) if part.strip()]


def normalize(statement: str) -> str:
    return " ".join(statement.lower().split()).rstrip(".!").rstrip()


def check(reference: str, answer: str, *, use_semantic: bool = True) -> list[dict[str, str | None]]:
    """Return verdicts in answer order, with the matching policy text."""
    evidence_by_statement = {}
    for statement in split_statements(reference, ignore_headings=True):
        key = normalize(statement)
        if key and not key.endswith("?"):
            evidence_by_statement.setdefault(key, statement)

    results = []
    for claim in split_statements(answer):
        key = normalize(claim)
        evidence = evidence_by_statement.get(key)
        if evidence is None and use_semantic and evidence_by_statement and key and not key.endswith("?"):
            matcher = load_local_matcher()
            if matcher is not None:
                evidence = matcher.find_evidence(evidence_by_statement.values(), claim)
        results.append({
            "claim": claim,
            "verdict": "supported" if evidence else "unsupported",
            "evidence": evidence,
        })
    return results


def read_examples() -> dict:
    return {
        "reference": (ROOT / "examples" / "policy.txt").read_text(encoding="utf-8").strip(),
        "cases": json.loads((ROOT / "examples" / "answers.json").read_text(encoding="utf-8")),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", nargs="?", type=Path, help="UTF-8 policy text file")
    parser.add_argument("answer", nargs="?", type=Path, help="UTF-8 answer text file")
    parser.add_argument("--example", metavar="CASE", help="run a bundled example, such as mixed")
    parser.add_argument("--exact", action="store_true", help="use whole-statement matching only")
    args = parser.parse_args()

    if args.example is not None:
        if args.reference or args.answer:
            parser.error("use --example by itself")
        examples = read_examples()
        reference = examples["reference"]
        cases = {case["id"]: case["answer"] for case in examples["cases"]}
        if args.example not in cases:
            parser.error(f"choose an example from {', '.join(cases)}")
        answer = cases[args.example]
    else:
        if not args.reference or not args.answer:
            parser.error("provide a reference and answer file or use --example")
        try:
            reference = args.reference.read_text(encoding="utf-8-sig")
            answer = args.answer.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError) as error:
            parser.error(str(error))

    print(json.dumps(check(reference, answer, use_semantic=not args.exact), indent=2))


if __name__ == "__main__":
    main()

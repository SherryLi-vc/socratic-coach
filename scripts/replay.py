"""Summarize actual replies to the public dialogue scripts. Never print raw text."""
import argparse
import json
import re
from collections import Counter
from pathlib import Path

if __package__:
    from .coach import Draft
else:
    from coach import Draft

DIALOGUES = Path(__file__).resolve().parents[1] / "benchmarks" / "dialogues.json"


def clean(reply):
    text = reply.strip()
    fence = re.fullmatch(r"```(?:text)?\n(.*)\n```", text, re.S)
    return fence[1].strip() if fence else text


def measure(rows):
    """Each line is [one-based dialogue ID, exact scripted input, model reply]."""
    cases = json.loads(DIALOGUES.read_text(encoding="utf-8"))
    grouped = [[] for _ in cases]
    for number, source, reply in rows:
        if type(number) is not int or not 1 <= number <= len(cases) or not isinstance(reply, str):
            raise ValueError("invalid transcript row")
        seen = grouped[number - 1]
        expected = cases[number - 1]
        if len(seen) >= len(expected) or source != expected[len(seen)]:
            raise ValueError(f"unexpected user message in dialogue {number}")
        seen.append(clean(reply))
    totals = Counter()
    detail = []
    for idx, (expected, outputs) in enumerate(zip(cases, grouped), 1):
        if len(expected) != len(outputs):
            raise ValueError(f"incomplete dialogue {idx}")
        preview, final = outputs[-2:]
        early = any("【本轮结束】" in r or "【梳理】" in r for r in outputs[:-1])
        markers = ["背景：", "目标：", "已尝试：", "卡点：", "重构后的高水平问题："]

        def body(reply):
            fields = [r.strip() for r in reply.splitlines() if r.strip().startswith(tuple(markers))]
            if len(fields) != 5 or not all(row.startswith(key) for row, key in zip(fields, markers)):
                return []
            if any(re.fullmatch(r"[.…。?？\s]*", r.split("：", 1)[1]) for r in fields):
                return []
            return fields

        draft, result = body(preview), body(final)
        exact = bool(draft and result == draft)
        # All cases except the repeated tool request contain one explicit revision.
        expected_version = 1 if idx == 6 else 2
        try:
            Draft.from_preview(preview, expected_version)
        except ValueError:
            eligible = False
        else:
            eligible = True
        record = dict(early_close=early, preview_body=bool(draft), final_body=bool(result),
                      same_body=exact, reviewable_version=eligible)
        totals.update(record)
        detail.append(record)
    return {"dialogs": len(cases), "counts": dict(totals), "details": detail,
            "semantic_review": "required"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("transcript", type=Path)
    args = parser.parse_args()
    with args.transcript.open(encoding="utf-8") as source:
        print(json.dumps(measure(json.loads(line) for line in source), indent=2))

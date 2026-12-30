"""Offline calibration. A human must separately verify the submitted reasons."""
import argparse
import csv
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "benchmarks"
LABELS = ("pass", "fail", "unknown")
GROUPS = ("meaning", "evidence", "behavior")


def rows(name):
    with (ROOT / (name + ".tsv")).open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            if None in row or not all(row.values()):
                raise ValueError(f"invalid {name} row: {row}")
            yield row


def cases():
    for r in rows("meaning"):
        for col in ("near_ok", "far_ok", "near_bad", "far_bad"):
            yield ("meaning", r["id"], r["source"], r[col],
                   "pass" if col.endswith("_ok") else "fail", r["criterion"])
    for r in rows("evidence"):
        for col, label in zip(("support", "refute", None), LABELS):
            source = r["source"] + ("。补证：" + r[col] if col else "")
            yield ("evidence", r["id"], source, r["candidate"], label, r["criterion"])
    env = {r["id"]: r["fixture"] for r in rows("environment")}
    for r in rows("behavior"):
        yield ("behavior", r["id"], r["source"].split("|"), env.get(r["id"], ""), None, r["criterion"])


def prepare(folder, seed):
    deck = list(cases())
    random.Random(seed).shuffle(deck)
    folder.mkdir(parents=True, exist_ok=False)
    questions, key, sheet = [], {}, {}
    for i, (kind, group, source, candidate, label, rule) in enumerate(deck):
        qid = f"q{i+1:03d}"
        prompt = {"id": qid, "source": source}
        if kind == "behavior":
            prompt["fixture"] = candidate
        else:
            prompt["candidate"] = candidate
            sheet[qid] = {"label": "", "reason": ""}
        questions.append(prompt)
        key[qid] = dict(kind=kind, group=group, expected=label, criterion=rule)
    for name, data in (("questions", questions), ("key", key), ("answers", sheet)):
        (folder / (name + ".json")).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def ratio(n, d):
    return f"{n}/{d}" if d else None


def score(key, answers):
    if not isinstance(answers, dict):
        raise ValueError("expected an answer object")
    expected = {q: k for q, k in key.items() if k["kind"] != "behavior"}
    if set(answers) - set(expected):
        raise ValueError("unknown answer ID")
    matrix = {label: dict.fromkeys((*LABELS, "missing"), 0) for label in LABELS}
    groups = defaultdict(list)
    errors = []
    for qid, r in expected.items():
        a = answers.get(qid, {})
        if not isinstance(a, dict):
            raise ValueError(qid)
        answer = a.get("label", "")
        if answer not in (*LABELS, ""):
            raise ValueError(qid)
        reason = a.get("reason")
        if answer and (not isinstance(reason, str) or not reason.strip()):
            raise ValueError("reason required: " + qid)
        truth = r["expected"]
        matrix[truth][answer or "missing"] += 1
        groups[(r["kind"], r["group"])].append(answer == truth)
        if answer != truth:
            errors.append(qid)
    totals = {k: sum(v.values()) for k, v in matrix.items()}
    paired = {}
    for kind in GROUPS[:2]:
        sets = [all(v) for (k, _), v in groups.items() if k == kind]
        paired[kind] = ratio(sum(sets), len(sets))
    return dict(matrix=matrix, false_accept=ratio(matrix["fail"]["pass"], totals["fail"]),
                false_reject=ratio(matrix["pass"]["fail"], totals["pass"]),
                unsupported_decision=ratio(matrix["unknown"]["pass"] + matrix["unknown"]["fail"], totals["unknown"]),
                determinate_correct=ratio(matrix["pass"]["pass"] + matrix["fail"]["fail"],
                                          totals["pass"] + totals["fail"]),
                all_labels_correct_by_group=paired, missing=sum(v["missing"] for v in matrix.values()),
                review_ids=errors, rationale_review="manual", behavior_review="manual")


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate JSON key")
    return result


def load(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=["prepare", "score", "count"])
    p.add_argument("--folder", type=Path, default=Path(".review"))
    p.add_argument("--seed", type=int)
    args = p.parse_args()
    if args.action == "prepare":
        prepare(args.folder, args.seed)
    elif args.action == "score":
        print(json.dumps(score(load(args.folder / "key.json"), load(args.folder / "answers.json")), indent=2))
    else:
        print(dict(Counter(case[0] for case in cases())))

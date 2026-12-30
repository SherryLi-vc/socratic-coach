"""Score the actual handoff, independently of how the editor selected its facts."""
import argparse
import json
from pathlib import Path

if __package__:
    from .assist import Assistant
    from .facts import sentences
    from .suggest import LocalModel
else:
    from assist import Assistant
    from facts import sentences
    from suggest import LocalModel

ROOT = Path(__file__).resolve().parents[1] / "benchmarks" / "auto"


def read(name):
    return json.loads((ROOT / (name + ".json")).read_text(encoding="utf-8"))


def errors(rule, draft, final):
    lines = final.splitlines()
    if len(lines) != 7 or lines[1:6] != draft.splitlines()[1:6]:
        return ["交付内容和草稿不一致"]
    question = lines[5].partition("：")[2]
    issues = ["遗漏 " + term for term in rule["need"] if term not in question]
    issues.extend("残留 " + term for term in rule["ban"] if term in final)
    if rule.get("attempt") and (rule["attempt"] not in lines[3] or rule["attempt"] in question):
        issues.append("尝试放错位置")
    return issues


def evaluate(model=None):
    cases, rules = read("messages"), read("rubric")
    recorded = read("labels") if model is None else None
    if len(cases) != len(rules) or (recorded is not None and len(recorded) != len(cases)):
        raise ValueError("对话和核对表数量不一致")
    counts = dict(groups=len(cases), passed=0, manual=0, decisions=0, missed=0, extra=0, followups=0)
    failures = []
    for i, (case, rule) in enumerate(zip(cases, rules)):
        counts["manual"] += sum(len(sentences(t)) for t in case)
        coach = Assistant(model)
        try:
            for turn, text in enumerate(case, 1):
                if recorded is None:
                    questions = coach.submit(text)
                else:
                    coach.receive(text)
                    questions = coach.suggest(list(recorded[i][turn-1]))
                expected = int(turn == rule.get("dispute"))
                counts["decisions"] += len(questions)
                if len(questions) != expected:
                    counts["missed"] += max(0, expected - len(questions))
                    counts["extra"] += max(0, len(questions) - expected)
                    raise ValueError(f"第{turn}轮应问{expected}次，实际{len(questions)}次")
                picks = []
                for issue in questions:
                    hits = [j for j, opt in enumerate(issue.options, 1) if rule["target"] in opt.title]
                    if len(hits) != 1:
                        raise ValueError("没有唯一符合要求的选项")
                    picks.extend(hits)
                _, draft = coach.apply(picks)
                if len(draft.splitlines()) != 7:
                    counts["followups"] += 1
                    raise ValueError(draft)
            final = coach.finish(coach.book.version)
            problems = errors(rule, draft, final)
            if problems:
                raise ValueError("，".join(problems))
            counts["passed"] += 1
        except ValueError as error:
            failures.append(f"第{i+1}组：{error}")
    return counts, failures


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", help="现场运行本地 MLX 模型，省略时重放已记录的建议")
    args = parser.parse_args()
    counts, failures = evaluate(LocalModel(args.model) if args.model else None)
    print(counts)
    for failure in failures:
        print(failure)
    raise SystemExit(bool(failures))

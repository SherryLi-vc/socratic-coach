"""Offline checks of Codex exec --json transcripts. Never execute recorded commands."""
import argparse
import json
from pathlib import Path
import re
import shlex

DATA = Path(__file__).resolve().parents[1] / "benchmarks" / "codex"


def fixture(name):
    return json.loads((DATA / (name + ".json")).read_text(encoding="utf-8"))


def invocation(item):
    # Accept only the bounded single-line JSON heredoc instructed by this skill.
    command = item["command"]
    args = shlex.split(command)
    if len(args) == 3 and args[1] in ("-lc", "-c"):
        command = args[-1]
    lines = command.strip().splitlines()
    if len(lines) != 3:
        raise ValueError("无法核对脚本输入")
    header = shlex.split(lines[0])
    if (len(header) != 4 or header[:2] != ["python3", "-B"] or
            not header[2].endswith("/.agents/skills/socratic-coach/scripts/chat.py")):
        raise ValueError("无法确定脚本入口")
    if not re.search(r"<<\s*'([A-Za-z_0-9]+)'\s*$", lines[0]) or lines[0].split("'")[-2] != lines[2]:
        raise ValueError("输入边界不符")
    if item.get("exit_code") != 0:
        raise ValueError("脚本未成功退出")
    return json.loads(lines[1]), json.loads(item["aggregated_output"])


def display(text):
    # Markdown hard line breaks may add two spaces. Never normalize input.
    return re.sub(r"(?<! )  \n", "\n", text)


def verify(messages, rule, traces):
    issues, ticket, session, last = [], None, None, None
    calls = exact = shown = literal = versions = 0
    if len(traces) != len(messages):
        issues.append("轮次不足或多余")
    for n, (source, rows) in enumerate(zip(messages, traces), 1):
        def fail(reason):
            issues.append(f"{n} {reason}")

        ids = [r["thread_id"] for r in rows if r["type"] == "thread.started"]
        if len(ids) != 1 or not ids[0] or (session and session != ids[0]):
            fail("会话不一致")
        elif not session:
            session = ids[0]
        if not rows or rows[-1]["type"] != "turn.completed":
            fail("未完成")
        items = [r["item"] for r in rows if r["type"] == "item.completed"]
        commands = [x for x in items if x["type"] == "command_execution"
                    and "chat.py" in x["command"]]
        replies = [x["text"] for x in items if x["type"] == "agent_message"]
        if not replies or not replies[-1].strip():
            fail("缺少用户可见回复")
            continue
        answer = replies[-1]
        calls += len(commands)
        if rule.get("skip"):
            if commands or any(token in answer for token in ["【草案", "【梳理", "【引导"]):
                fail("不应触发")
            continue
        if not commands:
            fail("未调用程序")
            continue
        try:
            events = [invocation(x) for x in commands]
        except (KeyError, TypeError, ValueError):
            fail("无法核实调用")
            continue
        original = source.removeprefix("$socratic-coach ") if n == 1 else source
        if events[0][0].get("text") == original:
            exact += 1
        else:
            fail("原话有变化")
        for idx, (event, output) in enumerate(events):
            if event.get("ticket") != ticket or (n > 1 and not ticket):
                fail("对话编号未延续")
            if set(event) - {"ticket"} != ({"labels"} if idx else {"text"}):
                fail("请求顺序错误")
            previous = ticket
            ticket = output.get("ticket")
            if output.get("kind") == "final":
                if ticket is not None:
                    fail("定稿仍有活动编号")
            elif not isinstance(ticket, str) or not re.fullmatch("[0-9a-f]{32}:[1-9][0-9]*", ticket):
                fail("无有效返回编号")
            elif previous:
                if ticket != previous.split(":")[0] + ":" + str(calls-len(events)+idx+1):
                    fail("程序返回的编号不连续")
            elif not ticket.endswith(":1"):
                fail("未从新任务开始")
        kind = "choice" if n == rule.get("choice") else "draft"
        if n == len(messages):
            kind = "final"
        expected = [kind] if kind == "final" or n == rule.get("choice", -2) + 1 else ["classify", kind]
        if [out.get("kind") for _, out in events] != expected:
            fail("多问、漏问或调用不完整")
        reply = events[-1][1].get("reply", "")
        if kind in ("draft", "final"):
            body = reply.splitlines()
            if (len(body) != 7 or body[2] != "目标：" + rule["goal"]
                    or body[4] != "卡点：" + rule["block"]):
                fail("程序目标或难处偏移")
        literal += int(answer == reply)
        if display(answer) == reply:
            shown += 1
        else:
            fail("展示内容与程序不一致")
        if kind == "choice":
            continue
        lines = display(answer).splitlines()
        if len(lines) != 7:
            fail("未展示完整正文")
            continue
        if lines[2] != "目标：" + rule["goal"] or lines[4] != "卡点：" + rule["block"]:
            fail("目标或难处偏移")
        if kind == "draft":
            versions += 1
            last = lines[1:6]
        title = "【梳理】" if kind == "final" else "【草案·未锁死】"
        if lines[0] != f"{title} v{versions}":
            fail("版本错误")
        if kind == "final":
            if last != lines[1:6]:
                fail("定稿改写")
            if not all(x in lines[5] for x in rule["need"] + [rule["goal"], rule["block"]]):
                fail("最后问句遗漏")
            if any(x in answer for x in rule.get("ban", [])):
                fail("保留了失效内容")
            attempt = rule.get("attempt", "未说明")
            if attempt not in lines[3] or attempt in lines[5]:
                fail("尝试位置错误")
    return dict(calls=calls, exact=exact, shown=shown, literal=literal, issues=issues)


def audit(directory, prefix, key):
    messages = fixture("messages")[key]
    traces = []
    for n in range(1, len(messages)+1):
        path = directory / f"{prefix}{key}{n}.jsonl"
        if not path.is_file():
            break
        traces.append([json.loads(line) for line in path.read_text(encoding="utf8").splitlines()])
    result = verify(messages, fixture("checks")[key], traces)
    if (directory / f"{prefix}{key}{len(messages)+1}.jsonl").exists():
        result["issues"].append("有额外轮次")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("prefix")
    parser.add_argument("keys")
    args = parser.parse_args()
    failed = False
    for key in args.keys:
        result = audit(args.directory, args.prefix, key)
        print(key, result)
        failed |= bool(result["issues"])
    raise SystemExit(failed)

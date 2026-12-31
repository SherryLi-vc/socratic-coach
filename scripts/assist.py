"""Resolve model suggestions against source-grounded facts, asking only on conflicts."""
import argparse
import re
from dataclasses import dataclass

if __package__:
    from .facts import Notebook, sentences, split_marked
    from .suggest import LocalModel, label, request
else:
    from facts import Notebook, sentences, split_marked
    from suggest import LocalModel, label, request

DAY = r'(?:周|星期)[一二三四五六日天]'
PRICE = r'(?:[0-9]+(?:\.[0-9]+)?|[零一二三四五六七八九十百千万两]+)元'
NUMBER = r'(?:[0-9]+(?:[.][0-9]+)?|[零一二三四五六七八九十百千万两]+)'
AMOUNT = NUMBER + r'(?:个|人|名|张|页|份|本|辆|分钟|小时|次|条|套|台|家|件|箱|组|场|天|公里|米)'
CHANGE = re.compile(r'改(?:为|成|到|回|一下)|更正|纠正|换成|调到|调成|说错了')
REMOVE = re.compile(r'^(?:取消|撤销|去掉|不再要求|不用再)')
KEEP = re.compile(r'^(?:其[他余]不变|别的照旧|其余照旧|其他照旧|还是原样)$')
GOAL = re.compile(r'^(?:我想|想要|想|我要|我需要|我的目标是|准备)')
RULE = re.compile(r'必须|不能|不准|不许|不得|别把|只[能许有]|最好|至少|不超过|最多|严禁|不要|不允许')
ATTEMPT = re.compile(r'^(?:我|我们)?(?:尝试过|试过|之前试过|已经试过|还没试|没试过)')
BLOCK = re.compile(r'太[多贵少慢远大重窄小难滑吵]|不够|都满了|已满|找不到|失败|来不及')
SPECULATE = re.compile(r'猜|怀疑|可能|推测|未经证实|没证实')
RECIPIENT = re.compile(r'只(?:能|许)?(?:发)?给|收件人|只发给')
TOPICS = (DAY, PRICE, AMOUNT, RECIPIENT)
PREFIX = re.compile(r'^(?:我的目标是|我需要|我希望|希望|我打算|打算|我计划|计划|我想要|想要|我想|我要|想|准备)(?=.)')


def safe_edit(fact, option, part):
    """Single candidate alone does not prove a safe edit."""
    if option.control.startswith("~"):
        return True
    if quantity(part):
        return False
    if re.search(r"而且|并且|同时|还得|且|[，；;]|如果|除非|只有.+才", fact.value):
        return False
    if option.control.startswith("-"):
        return True
    if fact.key == "目标":
        if RULE.search(fact.value) or any(re.search(t, fact.value) for t in TOPICS):
            return False
        return bool(option.fragment and re.match(r"^(?:改为|改成|换成)", part))
    if any(re.search(t, fact.value) and not re.search(t, part) for t in TOPICS):
        return False
    if SPECULATE.search(fact.value) and SPECULATE.search(part):
        return common(fact.value, part) >= 2
    # Do not overwrite an unrelated clause just because it shares “不能”.
    if not any(re.search(t, fact.value) and re.search(t, part) for t in TOPICS):
        return False
    if re.search(DAY, fact.value):
        # A new day for a different activity cannot replace the old activity.
        return CHANGE.sub("", re.sub(DAY, "", fact.value)) in CHANGE.sub("", re.sub(DAY, "", part))
    old_rules = set(RULE.findall(fact.value))
    return old_rules <= set(RULE.findall(part)) and common(fact.value, part) >= 2


@dataclass(frozen=True)
class Option:
    title: str
    control: str
    fragment: str = ""


@dataclass(frozen=True)
class Conflict:
    index: int
    source: str
    options: tuple


def divide(source):
    if "|" in source:
        raise ValueError("请用中文句号或逗号分开，不需要竖线。")
    # Preserve quoted statements and the link between a condition and its consequence.
    groups = []
    for row in sentences(source):
        if re.search(r'[「“”」]|如果|除非|只有.+才|虽然|即使|只要|否则', row):
            groups.append(row)
        else:
            groups.extend(x.strip() for x in re.split("，", row) if x.strip())
    if not groups:
        raise ValueError("请说说你的想法。")
    return tuple(groups)


def marked_source(source, pieces):
    """Place cuts without changing a single source character."""
    out, cursor = [], 0
    for piece in pieces:
        i = source.index(piece, cursor)
        out.extend([source[cursor:i], "|", piece, "|"])
        cursor = i + len(piece)
    out.append(source[cursor:])
    # Commas between cuts belong to the adjacent clause, never a fact of their own.
    result = re.sub(r"\|([ ，]*)\|", r"\1|", "".join(out))
    if split_marked(result) != tuple(pieces):
        raise ValueError("原话分段不清，请每件事写一句。")
    return result


def common(a, b):
    return len({a[i:i+2] for i in range(len(a)-1) if a[i:i+2] in b})


def quantity(text):
    """A named quantity update can supply its own literal unit, even an unfamiliar one."""
    match = re.fullmatch(r"(?:但|还是)?数量(?:再)?(?:改为|改成|调到|调成|换成)(" + NUMBER +
                         r")([一-龥]{1,4})", text)
    if not match:
        return None
    return match[1] + match[2], re.compile(r"(?<![0-9.])" + NUMBER + re.escape(match[2]))


def targets(facts, text):
    pool = [f for f in facts if f.key != "尝试"]
    if CHANGE.search(text) and not re.search(r"建议|提议|听说|也许|或许", text):
        pool = [f for f in pool if not re.search(r"建议|提议|听说|也许|或许", f.value)]
    update = quantity(text)
    if update:
        return [f for f in pool if update[1].search(f.value)]
    for pattern in TOPICS:
        if re.search(pattern, text):
            matches = [f for f in pool if re.search(pattern, f.value)]
            if pattern == AMOUNT:
                # One trip and twelve seats are different dimensions.
                units = {re.sub(NUMBER, '', v) for v in re.findall(pattern, text)}
                matches = [f for f in matches if any(re.sub(NUMBER, "", v) in units for v in re.findall(pattern, f.value))]
            if matches:
                return matches
    if SPECULATE.search(text):
        matches = [f for f in pool if SPECULATE.search(f.value)]
        if matches:
            return matches
    return [f for f in pool if common(f.value, text)]


def replacement(fact, text):
    """Keep the prior unit's surroundings for a bare change such as 改到周六."""
    update = quantity(text)
    if update:
        new_value, pattern = update
        originals = pattern.findall(fact.value)
        if len(originals) == 1 and fact.value.count(originals[0]) == 1:
            old_value = originals[0]
            return Option(f"把「{fact.value}」中的{old_value}换成{new_value}",
                          f"~{fact.key}:{old_value}", new_value)
        return Option(f"替换「{fact.value}」", "=" + fact.key)
    for pattern in (DAY, PRICE, AMOUNT):
        old, new = re.findall(pattern, fact.value), re.findall(pattern, text)
        if len(old) != 1 or len(new) != 1:
            continue
        a, b = old[0], new[0]
        if pattern == AMOUNT and re.sub(NUMBER, "", a) != re.sub(NUMBER, "", b):
            continue
        stub, tail = text.split(b, 1)
        if ((not tail or fact.value.endswith(a + tail)) and re.fullmatch(
                r'(?:但|不过|还是)?(?:日期|时间|人数|数量|价格|金额|上限|预算|费用)?(?:再)?(?:改为|改到|改成|调到|调成|换成)', stub)):
            return Option(f"把「{fact.value}」中的{a}换成{b}", f"~{fact.key}:{a}", b)
    fragment = ""
    if fact.key == "目标":
        match = re.fullmatch(r"(?:改为|改成|换成)(.+)", text)
        if match:
            fragment = match[1]
    return Option(f"替换「{fact.value}」", "=" + fact.key, fragment)


def classify(text, guess):
    if ATTEMPT.search(text) and not RULE.search(text):
        return "尝试"
    if GOAL.search(text):
        return "目标"
    if RULE.search(text) or SPECULATE.search(text):
        return "条件"
    if BLOCK.search(text):
        return "难处"
    if guess == "尝试" and re.search(r"试了|用过|做过|找过|已经.+过", text):
        return "尝试"
    if guess in ("目标", "难处", "条件"):
        return guess
    # An unsupported model label must never suppress a source clause.
    return "条件"


class Assistant:
    def __init__(self, model):
        self.book = Notebook()
        self.model = model
        self.serial = 0
        self.pending = None
        self.last = None
        self.shown = False

    def receive(self, text):
        if self.pending is not None:
            raise ValueError("请先处理当前分歧。")
        self.shown = False
        self.last = None
        parts = divide(text)
        marked_source(text, parts)
        self.serial += 1
        event = "input-" + str(self.serial)
        self.book.receive(event, text)
        self.pending = (text, parts, event)
        return [request(part, self.book.facts) for part in parts]

    def submit(self, text):
        prompts = self.receive(text)
        return self.suggest([self.model(prompt) for prompt in prompts])

    def suggest(self, responses):
        if self.pending is None:
            raise ValueError("没有需要整理的新消息。")
        source, parts, event = self.pending
        self.last = None
        if len(responses) != len(parts):
            raise ValueError("模型没有逐句返回建议，请重试。")
        facts = self.book.facts
        occupied = {f.key for f in facts}
        choices, conflicts = [], []
        guesses = tuple(label(response) for response in responses)
        # Prefer an explicit difficulty to a weak model guess earlier in the turn.
        kinds = [classify(part, guess) for part, guess in zip(parts, guesses)]
        clear_blocker = any(kind == "难处" and BLOCK.search(part)
                            for kind, part in zip(kinds, parts))
        for i, (part, guess) in enumerate(zip(parts, guesses)):
            next_part = parts[i+1] if i+1 < len(parts) else ""
            add = Option("另加一条", f"+条件{self.serial}_{i}")
            if KEEP.fullmatch(part) or (part in ("可以", "补充一下", "更正", "还要", "另外") and next_part):
                choices.append(Option("说明", "略"))
                continue
            if any(f.value == part for f in facts):
                choices.append(Option("已保留", "略"))
                continue
            prev = parts[i-1] if i else ""
            reported = re.search(r"建议|听说|考虑|或许|如果|也许|要不要|打算|可能|[？?「“]", part)
            change = bool(CHANGE.search(part) or prev in ("更正", "纠正"))
            if re.search(r"(?:不要|不|不能|不许|不用|别|不得|不准|禁止)(?:改|换|调|取消|撤销)", part):
                choices.append(add)
                continue
            remove = bool(REMOVE.search(part))
            matches = targets(facts, part)
            if change and re.match(r'^不.+了$', prev) and any(
                    f.key == "目标" and common(f.value, prev) for f in facts):
                matches = [f for f in facts if f.key == "目标"]
            if remove:
                matches = [f for f in matches if f.key.startswith(("条件", "背景"))]
                topic = re.sub(r"(限制|要求|规定)$", "", REMOVE.sub("", part))
                matches = [f for f in matches if topic and topic in f.value]
            exclusive = any(re.search(t, part) and matches and re.search(t, matches[0].value)
                            for t in (DAY, PRICE, RECIPIENT))
            if re.match(r'^不.+了$', part) and CHANGE.match(next_part) and any(
                    f.key == "目标" and common(f.value, part) for f in facts):
                choices.append(Option("已更正", "略"))
                continue
            uncertain_edit = (guess in ("修改", "撤销") and matches and not change and not remove
                              and not ATTEMPT.search(part) and not RULE.search(part)
                              and any(common(f.value, part) >= 2 for f in matches))
            if reported and (change or remove or exclusive or uncertain_edit):
                choices.append(add)
                continue
            if change or remove or exclusive or uncertain_edit:
                pool = matches or [f for f in facts if f.key != "尝试"]
                opts = tuple(Option(f"撤销「{f.value}」", "-" + f.key) if remove
                             else replacement(f, part) for f in pool)
                if len(matches) == 1 and (change or remove) and safe_edit(matches[0], opts[0], part):
                    choices.append(opts[0])
                elif opts:
                    conflicts.append(Conflict(i, part, opts + (add,)))
                    choices.append(None)
                else:
                    choices.append(add)
                continue
            kind = kinds[i]
            if kind == "难处" and clear_blocker and not BLOCK.search(part):
                kind = "条件"
            if kind == "目标" and "目标" in occupied:
                prior = next((f for f in facts if f.key == "目标"), None)
                if prior and GOAL.search(part):
                    conflicts.append(Conflict(i, part, (replacement(prior, part), add)))
                    choices.append(None)
                    continue
                kind = "条件"
            if kind == "条件" or kind in occupied:
                choices.append(add)
            else:
                prefix = PREFIX.match(part) if kind == "目标" else None
                choices.append(Option("新增" + kind, "+" + kind, part[prefix.end():] if prefix else ""))
                occupied.add(kind)
        self.last = (guesses, tuple(choices), tuple(conflicts))
        return tuple(conflicts)

    def apply(self, selections=()):
        if self.pending is None or self.last is None:
            raise ValueError("请先取得本轮建议。")
        source, parts, event = self.pending
        _, proposals, conflicts = self.last
        if len(selections) != len(conflicts):
            raise ValueError("仍有分歧待处理。")
        chosen = list(proposals)
        for issue, selection in zip(conflicts, selections):
            if type(selection) is not int or not 1 <= selection <= len(issue.options):
                raise ValueError("请选择列出的编号。")
            chosen[issue.index] = issue.options[selection-1]
        pieces, controls = [], []
        for part, option in zip(parts, chosen):
            if option.fragment:
                left, right = part.split(option.fragment, 1)
                for value, op in ((left, "略"), (option.fragment, option.control), (right, "略")):
                    if value:
                        pieces.append(value)
                        controls.append(op)
            else:
                pieces.append(part)
                controls.append(option.control)
        before = {f.key: f.display for f in self.book.facts}
        # Changed prices can invalidate an earlier conclusion about affordability.
        changed_price = any(
            op.startswith(("=", "~", "-")) and
            re.search(PRICE, before.get(op[1:].split(":")[0], ""))
            for op in controls)
        uncertain = ()
        if (changed_price and re.search("超支|超预算|报价.*超|买不起", before.get("难处", ""))
                and not any(op.startswith(("=难处", "~难处", "-难处")) for op in controls)):
            uncertain = ("难处",)
        self.book.review(event, controls, marked=marked_source(source, pieces), recheck=uncertain)
        self.pending = None
        after = {f.key: f.display for f in self.book.facts}
        diff = [(before.get(k), after.get(k)) for k in dict.fromkeys([*before, *after])
                if before.get(k) != after.get(k)]
        if "目标" not in after:
            return diff, "你最后想做到什么？"
        if "难处" not in after:
            return diff, "眼下最难的是哪一步？"
        return diff, self.preview()

    def preview(self):
        draft = self.book.preview("preview-" + str(self.serial))
        self.shown = True
        return draft

    def discard(self):
        """Explicitly withdraw the pending turn without restoring stale approval."""
        if self.pending is None:
            raise ValueError("没有待处理的消息。")
        source, _, event = self.pending
        self.book.review(event, ["略"] * len(sentences(source)))
        self.pending = None
        self.last = None
        if {"目标", "难处"} <= {f.key for f in self.book.facts}:
            return self.preview()
        return "已撤回，请重新说。"

    def finish(self, version):
        if self.pending is not None or not self.shown or type(version) is not int:
            raise ValueError("请先处理修改。")
        return self.book.confirm("finish-" + str(version), f"确认 v{version}")


def chat(coach):
    print("直接说你想做什么、卡在哪里。需要你选时才会提问。输入“定稿”拿到当前版本，“退出”停止。")
    while True:
        text = input("你 > ").strip()
        if not text:
            continue
        if text == "退出":
            return
        if text == "定稿":
            try:
                print(coach.finish(coach.book.version))
                return
            except ValueError:
                print("还没有完整的草案，请先补充目标和难处。")
                continue
        try:
            questions = coach.submit(text)
            answers = []
            for issue in questions:
                print(f"“{issue.source}”是指哪一项？")
                for i, option in enumerate(issue.options, 1):
                    print(f"{i}. {option.title}")
                while True:
                    ans = input("选编号，或输入“撤回”重说本轮 > ").strip()
                    if ans == "退出":
                        return
                    if ans == "撤回":
                        break
                    if ans in {str(i+1) for i in range(len(issue.options))}:
                        answers.append(int(ans))
                        break
                if ans == "撤回":
                    break
            if len(answers) != len(questions):
                print(coach.discard())
                continue
            diff, reply = coach.apply(answers)
            for old, new in diff:
                if old is not None:
                    print(f"已改：{old} → {new}" if new else f"已撤销：{old}")
            print(reply)
        except ValueError as error:
            print("这轮没有成功完成。", error)
            if coach.pending:
                print(coach.discard())


def main():
    parser = argparse.ArgumentParser(description="本地多轮提问助手")
    parser.add_argument("--model", required=True, help="本地 MLX 模型目录")
    args = parser.parse_args()
    try:
        chat(Assistant(LocalModel(args.model)))
    except (KeyboardInterrupt, EOFError):
        print("已停止。")
    except (ImportError, OSError, ValueError) as error:
        parser.error(f"请检查 mlx-lm 和本地模型文件：{error}")


if __name__ == "__main__":
    main()

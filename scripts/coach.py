"""Optional host-side guard for reviewed coaching events. No model or I/O."""
from dataclasses import dataclass
from typing import Optional, Tuple
import re

LABELS = {
    "zh": ("背景", "目标", "已尝试", "卡点", "重构后的高水平问题"),
    "en": ("Context", "Goal", "Attempts", "Blocker", "Reframed question"),
}


def line(value):
    if not isinstance(value, str) or not value.strip() or len(value.splitlines()) != 1 or value != value.strip():
        raise ValueError("expected one nonempty trimmed line")
    return value


@dataclass(frozen=True)
class Draft:
    context: str
    goal: str
    attempts: str
    blocker: str
    question: str
    language: str = "zh"

    def __post_init__(self):
        for value in self.fields():
            line(value)
        if self.language not in LABELS:
            raise ValueError("unsupported template language")

    def fields(self):
        return self.context, self.goal, self.attempts, self.blocker, self.question

    def body(self):
        sep = "：" if self.language == "zh" else ": "
        return "\n".join(label + sep + value for label, value in zip(LABELS[self.language], self.fields()))


@dataclass(frozen=True)
class Session:
    phase: str = "collect"
    version: int = 0
    shown: Optional[Draft] = None
    seen: Tuple[str, ...] = ()

    def step(self, event_id, action, *, draft=None, version=None):
        """Host supplies unique IDs and explicit user actions, never generated approvals."""
        line(event_id)
        if event_id in self.seen:
            return self
        if self.phase in ("closed", "final"):
            raise ValueError("start a new session")
        seen = self.seen + (event_id,)
        if action == "show" and self.phase != "exit" and type(draft) is Draft and version is None:
            return Session("review", self.version + 1, draft, seen)
        if draft is not None:
            raise ValueError("edits require a new preview")
        if action == "confirm":
            if self.phase != "review" or type(version) is not int or version != self.version:
                raise ValueError("current preview required")
            return Session("final", self.version, self.shown, seen)
        if version is not None:
            raise ValueError("unexpected version")
        if self.phase == "exit":
            if action == "leave":
                return Session("closed", self.version, None, seen)
            if action == "resume":
                return Session("review" if self.shown else "collect", self.version, self.shown, seen)
        elif action == "request_exit":
            return Session("exit", self.version, self.shown, seen)
        elif action == "invalidate":
            return Session("collect", self.version, None, seen)
        raise ValueError("invalid transition")

    def render(self):
        if self.phase not in ("review", "final"):
            raise ValueError("no visible draft")
        zh = self.shown.language == "zh"
        if self.phase == "review":
            title = "【草案·未锁死】" if zh else "Draft"
            end = ("【进度】四段及问句已列出，请确认或修订。" if zh else
                   "Progress: Review the four fields and question. Confirm or revise.")
        else:
            title = "【梳理】" if zh else "Summary"
            end = ("【本轮结束】问清楚这一步已完成。建议交给 grill-me 逐项讨论设计选择。备选：需求规格梳理。" if zh else
                   "Round complete. Clarification is done. Try grill-me for design decisions or a requirements review.")
        return f"{title} v{self.version}\n{self.shown.body()}\n{end}"


def check_quote(turns, index, start, quote):
    """Check provenance only. Offsets are Unicode code points, zero based."""
    line(quote)
    if type(index) is not int or not 0 <= index < len(turns):
        return False
    role, text = turns[index]
    return role == "user" and type(start) is int and start >= 0 and text.startswith(quote, start)


def lint_zh(text, kind):
    """Structural checks for the repository's Chinese reply templates."""
    if kind not in ("ask", "draft", "final"):
        raise ValueError(kind)
    errors = []
    lines = text.strip().splitlines()
    if kind != "final" and (not lines or not re.match(r"【进度】\S", lines[-1])):
        errors.append("progress")
    if re.search(r"(?m)^(?:[- ]*|【)(?:Context|Goal|Attempts|Blocker|XY)(?:】|[:：])|手段 Y|目的 X", text):
        errors.append("labels")
    if kind == "ask":
        if "【引导】" not in lines or not 1 <= len(re.findall(r"(?m)^\d+[.]\s+\S", text)) <= 2:
            errors.append("questions")
    else:
        for label in LABELS["zh"]:
            if len(re.findall(r"(?m)^(?:- )?" + label + r"：\S", text)) != 1:
                errors.append(label)
        header = "【梳理】" if kind == "final" else "【草案·未锁死】"
        if not text.strip().startswith(header):
            errors.append("header")
        if kind == "final" and not all(token in text for token in ("【本轮结束】", "grill-me", "备选")):
            errors.append("closing")
    return errors


def permits(value, relation, limit):
    """Compare reviewed integer quantities expressed in the same base unit."""
    if type(value) is not int or type(limit) is not int:
        raise ValueError("use exact integer base units")
    import operator
    predicates = {"<": operator.lt, "<=": operator.le, "=": operator.eq,
                  ">=": operator.ge, ">": operator.gt}
    if relation not in predicates:
        raise ValueError("invalid relation")
    return predicates[relation](value, limit)


def counterexample(left, right):
    """Return a witness for two simple integer predicates, or None if equivalent."""
    points = {limit + delta for _, limit in (left, right) for delta in (0, -1, 1)}
    for value in sorted(points):
        if permits(value, *left) != permits(value, *right):
            return value
    return None

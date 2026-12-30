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
            if re.fullmatch(r"[.…。?？\s]+", value):
                raise ValueError("placeholder field")
        if self.language not in LABELS:
            raise ValueError("unsupported template language")

    @classmethod
    def from_preview(cls, text, version):
        """Parse one complete Chinese preview. The host must review its meaning."""
        if type(version) is not int or version < 1 or lint_zh(text, "draft"):
            raise ValueError("invalid preview")
        lines = [row.strip() for row in text.splitlines() if row.strip()]
        if not re.fullmatch(rf"【草案·未锁死】\s*v{version}", lines[0]):
            raise ValueError("wrong preview version")
        return cls(*(row.split("：", 1)[1].strip() for row in lines[1:6]))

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
    """Check our Chinese templates only. An empty list is not semantic approval."""
    if kind not in ("ask", "draft", "final"):
        raise ValueError(kind)
    errors = []
    lines = [row.strip() for row in text.splitlines() if row.strip()]
    progress = [i for i, row in enumerate(lines) if row.startswith("【进度】")]
    if kind != "final" and (progress != [len(lines) - 1] or
                            not re.match(r"【进度】\s*\S", lines[-1])):
        errors.append("progress")
    if kind == "final" and progress:
        errors.append("progress")
    forbidden = {
        "ask": ("【梳理】", "【草案·未锁死】", "【本轮结束】"),
        "draft": ("【梳理】", "【引导】", "【本轮结束】"),
        "final": ("【草案·未锁死】", "【引导】"),
    }
    if any(row.startswith(forbidden[kind]) for row in lines):
        errors.append("mixed phases")
    labels = r"^(?:[- ]*|【)(?:Context|Goal|Attempts|Blocker|XY)(?:】|[:：])"
    for row in lines:
        unquoted = re.sub(r'「[^」]*」|“[^”]*”|`[^`]*`', "", row)
        if re.match(labels, row) or re.search(r"(?:手段\s*Y|目的\s*X)(?![A-Za-z])", unquoted):
            errors.append("labels")
            break
    if kind == "ask":
        index = lines.index("【引导】") if "【引导】" in lines else -1
        questions = lines[index + 1:-1]
        if (lines.count("【引导】") != 1 or len(questions) not in (1, 2)
                or any(not re.match(rf"^{i}[.]\s*\S", row) for i, row in enumerate(questions, 1))):
            errors.append("questions")
    else:
        header = "【梳理】" if kind == "final" else "【草案·未锁死】"
        if not lines or not re.fullmatch(header + r"(?:\s*v[1-9][0-9]*)?", lines[0]):
            errors.append("header")
        for i, label in enumerate(LABELS["zh"], 1):
            pattern = rf"^(?:- )?{label}：\s*\S"
            if i >= len(lines) or not re.match(pattern, lines[i]):
                errors.append(label)
            elif re.fullmatch(r"[.…。?？\s]+", lines[i].split("：", 1)[1]):
                errors.append("placeholder")
        if len(lines) != 7:
            errors.append("structure")
        if kind == "final" and (not lines or not lines[-1].startswith("【本轮结束】")
                                or not all(t in lines[-1] for t in ("grill-me", "备选"))
                                or re.search("[？?]", lines[-1])):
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


@dataclass(frozen=True)
class QuestionChecks:
    """Host-reviewed phrases. A flag requests review, not a semantic verdict."""
    required: Tuple[Tuple[str, ...], ...] = ()
    superseded: Tuple[str, ...] = ()

    def __post_init__(self):
        if type(self.required) is not tuple or type(self.superseded) is not tuple:
            raise ValueError("use immutable phrase lists")
        for alternatives in self.required:
            if type(alternatives) is not tuple or not alternatives:
                raise ValueError("provide at least one phrasing per constraint")
            for word in alternatives:
                line(word)
        for word in self.superseded:
            line(word)

    def review(self, question):
        line(question)
        missing = [i for i, options in enumerate(self.required)
                   if not any(option in question for option in options)]
        old = [i for i, term in enumerate(self.superseded) if term in question]
        return {"missing": missing, "superseded": old}


def review_candidate(session, text, checks):
    """Read-only review before the host displays anything. Never auto-approve."""
    draft = Draft.from_preview(text, session.version + 1)
    warnings = checks.review(draft.question)
    if len(set(draft.fields())) < 3:
        warnings["repeated_fields"] = True
    return draft, warnings

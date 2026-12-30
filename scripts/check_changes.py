"""Replay trusted user choices, not inferred labels. No network, no answer key."""
import json
from pathlib import Path

if __package__:
    from .facts import Notebook
else:
    from facts import Notebook


def replay(dialogue, choices):
    if len(dialogue) != len(choices) + 1 or dialogue[-1] != "确认最新草案和问句，按原样交付。":
        raise ValueError("incomplete or unconfirmed test dialogue")
    book = Notebook()
    previews = []
    for n, actions in enumerate(choices):
        event = str(n)
        book.receive(event, dialogue[n])
        book.review(event, actions)
        previews.append(book.preview("show-" + event))
    final = book.confirm("user-button", f"确认 v{book.version}")
    return previews, final


def run():
    root = Path(__file__).resolve().parents[1] / "benchmarks"
    cases, controls = [json.loads((root / name).read_text(encoding="utf-8"))
                       for name in ("changes.json", "choices.json")]
    if len(cases) != len(controls):
        raise ValueError("missing test controls")
    return [replay(case, choices) for case, choices in zip(cases, controls)]


if __name__ == "__main__":
    for i, (previews, final) in enumerate(run(), 1):
        print(f"\n案例 {i}")
        print(final)

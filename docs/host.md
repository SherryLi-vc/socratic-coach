# Optional host integration · 可选宿主接入

The complete [Skill](../SKILL.md) now calls [scripts/chat.py](../scripts/chat.py) by default for supported Chinese sessions. See [usage and storage](chat.md). The lower-level example below is for hosts implementing their own integration. A host must own the event log, serialize transitions per session, display the rendered text and bind explicit user actions to the displayed version. Do not let a model submit confirmation events or override the final body.

```python
from scripts.coach import Draft, Session, check_quote, counterexample

turns = [("user", "I need to find old notes. Keyword search misses them.")]
assert check_quote(turns, 0, 2, "need to find old notes")
draft = Draft("Old notes", "Find old notes", "Keyword search",
              "Search misses notes", "How can I find old notes when keyword search misses them?", "en")
session = Session().step("preview-1", "show", draft=draft)
print(session.render())
# Only after a real user explicitly confirms displayed v1:
session = session.step("user-2", "confirm", version=1)
print(session.render())
assert counterexample(("<=", 500), ("<", 500)) == 500
```

| Event | Contract |
|---|---|
| show | Supply a reviewed Draft. Send the preview and commit the returned state only on successful display. Each new preview increments the version. |
| invalidate | Retire a preview while resolving an edit or conflict. A correction overrides any confirmation in that turn. |
| confirm | Bind to the current displayed version. Render the exact body. Do not regenerate it. |
| request_exit | Suspend clarification. Only resume or leave is allowed while waiting. |
| resume / leave | Resume the previous phase or close without dispatching anything. |

Use a fresh Session for each task. Keep the latest returned immutable state, persist atomically if needed, and suppress delivery when step returns the same object for a duplicate event. This library does not authenticate senders, capture chat, store data or call a model. The language templates support zh and en. Other languages can use the skill without these templates.

程序仅核对可信事件和已审核字段。check_quote 使用从零开始的消息索引和 Unicode 字符位置，核对用户角色与原文片段，无法证明引文支持结论。counterexample 用于同一基础单位、整数域上的两个单一关系式，只需检查分界值和相邻整数。金额应先统一成最小单位，不能直接处理浮点、复杂区间或从文本猜出的单位。

宿主应先核对用户原意，再提交结构化字段。用户更正时先失效旧稿，确认与更正同轮出现按更正处理。用户切换语言要重新展示译稿。模板检查只覆盖指定格式，无法判断追问价值、隐含推荐或事实真伪。仅加载 Markdown 时不存在运行时强制拦截。

### 怎样接住模型的草案

模型可能把草案和结尾写在一起，也可能只写省略号。中文七行模板可用 `Draft.from_preview(text, session.version + 1)` 检查。缺字段、版本不对、混入结尾或只填省略号时会抛出 ValueError。此时保留上一份有效内容，展示错误并请对方补正。收到更正先执行 invalidate，不再接受旧确认。解析成功仍要逐项核对用户原话，再用 show 展示。不要让模型自行发出 confirm。

普通对话中，用户说“确认”后，模型有时忘记带上原来的五行。接入程序时只发送 Session.render() 返回的终稿。不要把模型另写的结尾拼上去。

### 防止改口后又写回旧数字

```python
from scripts.coach import QuestionChecks
check = QuestionChecks(required=(("800元", "八百元"), ("含税", "税费算在内")),
                       superseded=("500元", "五百元"))
flags = check.review("含税最多500元，怎么订会议室？")
assert flags == {"missing": [0], "superseded": [0]}
```

这里的 0 指第一组说法。由主持人根据用户最新原话整理需要保留和已经取消的内容。只检查问句，不让背景里出现的数字掩盖问句里的遗漏。出现提示时先核对再展示。没有提示也不代表含义正确。“不是八百元”也包含“八百元”。相同意思还可能有新的说法，不能一看到提示就拒绝。

`review_candidate(session, text, checks)` 在展示前同时检查版本、格式和指定词句。返回候选和需要核对的地方，不会修改状态。任何提示都应先核对用户原话。确认是同义表达后可以继续，不应自动改写。常规流程见[检查表](checklist.md)。

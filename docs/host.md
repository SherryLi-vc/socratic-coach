# Optional host integration · 可选宿主接入

Loading [SKILL.md](../SKILL.md) works on its own. Python helpers are opt-in. A host must own the event log, serialize transitions per session, display the rendered text and bind explicit user actions to the displayed version. Do not let a model submit confirmation events or override the final body.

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

# 改了主意，别丢掉其他要求

“只能周一去”改成“只能周二去”，并不表示轮椅可以不带。原话保留模式让你指定哪一句变了。程序会保留没动过的内容，直到你看过并确认新稿。

## 自己试一次

在项目目录用 Python 3.9 或更新版本运行。无需联网，也不用安装额外的包。

```sh
python3 scripts/facts.py
```

按提示逐行输入下面的内容。第一句是你的原话，接着四行分别告诉程序怎么记。第二次只改一天。空白行表示这次没有旧条目需要重新核实，直接按回车。

```text
想参观展览。门票难订。只能周一去。要带轮椅。
+目标@想
+难处
+条件时间
+条件出行
只能周二去。
=条件时间

确认 v2
```

你会看到这个问题：

> 只能周二去；要带轮椅；门票难订。怎样才能参观展览？

每件事写成一句，用中文句号分开。小数点不会拆开。每句都要做一次选择，写错时可以重试。

| 你想做什么 | 输入 |
|---|---|
| 新增目标、难处或尝试 | `+目标`、`+难处`、`+尝试` |
| 新增一条限制或背景 | `+条件时间`、`+背景地点`，名称由你定 |
| 更改一条已有内容 | `=条件时间`，必须使用原来的名称 |
| 取消时间限制 | 先说“时间不限了。”，再输入 `-条件时间` |
| 不保存一句重复的话 | `略` |
| 去掉开场白 | 对“更正，只有周二有空”可用 `=条件时间@更正，` |
| 确认或停止 | 单独输入当前版本，如 `确认 v2`，或输入 `退出` |

默认整句保存。@ 后要写出原句里要略去的开头，直到逗号，目标还可以略去“想”。别把有用的条件和客套话放在一起。你可以看到每条内容来自第几轮、第几句。

## 谁负责什么

- 你或获得授权的界面决定哪些话要记、要改、要撤销。程序不会猜“第二个”代表什么，也不会替你决定两句话是否互相矛盾。没弄清时先停下来问。
- 程序把目标、背景、条件和难处放进问句。试过的办法单独写在“已尝试”里，避免把旧做法当成必须遵守的要求。如果同一句还有限制，把限制另写一句。
- 一轮里有一个操作不合规则整轮重填。收到更正时，旧确认立即失效。即便最后改回原值，也要确认新版本。
- 这项功能需要程序接入。只加载 SKILL.md 时依然由模型写作。此工具在当前进程保存中文记录，关掉后不自动恢复。退出前请自行保存需要的结果，注意终端也可能保留显示历史。

## 给接入工具的开发者

```python
from scripts.facts import Notebook

book = Notebook()
book.receive("m1", "想参观展览。门票难订。只能周一去。要带轮椅。")
book.review("m1", ["+目标@想", "+难处", "+条件时间", "+条件出行"])
print(book.preview("display1"))
book.receive("m2", "只能周二去。")
book.review("m2", ["=条件时间"])
print(book.preview("display2"))
# Only after the user explicitly accepts the displayed revision.
print(book.confirm("click2", "确认 v2"))
```

Create one Notebook per task. Serialize incoming events. Keep event IDs unique and bind confirmation to the version actually displayed. A correction takes priority over a simultaneous yes. Call receive before reviewing edits. A repeated receipt returns False and a repeated confirmation returns None. Do not send duplicate output. A failed review leaves the message pending. Retry review with the complete list of choices. Use the host's trusted user controls for review and confirmation. Never grant those actions to a model.

Render preview verbatim. If delivery fails, do not enable confirmation. Preserve the last delivered preview or retry delivery of that exact text. On an explicit follow-up to a completed task, use `updated = book.amend("m3", "只能周三去。")`, then review, preview and confirm on the new object. The original stays final. Supply a new task ID to separate concurrent branches.

The history holds full source messages, operator decisions and immutable fact snapshots. Treat it as private. This helper does not authenticate callers, persist data or verify the meaning of a selection.

[看新对话的测试结果](changes.md) · [查看程序](../scripts/facts.py)

## 只改一句里的几个字

原来的目标是“把报告每周只交给组长”。要把每周改成每月，可输入“每月”，然后选 `~目标:每周`。程序只换掉“每周”，其余字原样保留。找不到旧词、旧词出现两次都会停下。新内容来自当前输入，不能由程序编造。原片段和原条目仍保存在历史记录中。

一句里有多件事，可以自己加竖线。例如“改成|每月|，收件人不变”分别选 `略`、`~目标:每周`、`略`。接入时把未插竖线的原话交给 receive，带竖线的副本作为 review 的 marked 参数。程序会检查去掉竖线后能否逐字还原。

**条件改了，旧结论还成立吗？** 原来限价 500 元，现有报价都超了。现在上限 800 元，旧报价是否还超支需要重查。程序问哪些旧条目要重新核实时，填“难处”。接入时可用 `recheck=["难处"]`。在你明确更新这条事实之前，问题里会保留“此前……改动后待核实”。只有你能判断哪些条目相互影响。

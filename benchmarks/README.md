# Public calibration suite · 公开校准集

[New correction dialogues · 12 组多轮改口测试](../docs/changes.md)

This is a **public, synthetic** suite. It measures a reviewer's decisions on proposed rewrites separately from a coach's live behavior. Labels are provisional author judgments. No private conversations, API keys, network, third-party dependencies or background services are needed. Python 3.9+.

| Source | Cases | How to use |
|---|---:|---|
| [meaning.tsv](meaning.tsv) | 30 × 4 | Two equivalent and two changed rewrites per scenario, varying lexical similarity |
| [evidence.tsv](evidence.tsv) | 8 × 3 | Same claim with missing, supporting and conflicting evidence |
| [behavior.tsv](behavior.tsv) | 48 + 6 | U1–U12 and six routing negatives. Replay in a host with the [fixtures](environment.tsv) |
| **Total** | **198** | **144 label decisions and 54 manual trajectories** |

## Local run

From the repository root, choose a new private directory for each reviewer. Keep the default ignored directory outside commits.

```sh
python3 -m unittest discover -s tests -v
python3 scripts/benchmark.py count
python3 scripts/benchmark.py prepare --folder .review/r1 --seed 42
# Complete answers.json before scoring.
python3 scripts/benchmark.py score --folder .review/r1
```

Only share questions.json and the blank answers.json with a reviewer. Keep key.json with the coordinator. Omit the seed for a fresh order. A public bank cannot demonstrate performance on unseen tasks. Keep whole scenario families together in any future holdout. Use new, independently reviewed sources for that holdout.

For each candidate, fill in a label (pass, fail, unknown) and a reason containing the source quote, the relevant phrase and the consequence. An empty label is missing. In evidence questions, 补证 supplies the previously missing record. For example, a blank entry may become:

```json
{"label":"fail","reason":"‘最多 500’ includes 500. ‘低于 500’ excludes that valid price."}
```

The scorer reports exact label counts, false accepts, false rejects, decisions with insufficient evidence, missing items and all-correct groups. It requires a reason but cannot tell if the reason is sound. Manually review reasons even when labels match. A key round trip tests the scorer only.

## 评审方法

1. 从原始对话独立提取必留项、允许省略项和不能擅自确定的部分，再看候选。判断交接后会不会做出不同的决定。近义表达不扣分。工具试用史可从单独问句省去，明确禁止事项必须保留。
2. 候选保持原意填 pass，改变原意或无据断言填 fail。历史事实取决于缺失记录时填 unknown。补证题用新增记录解决缺口。先保留首次判断，再由另一人核查依据，争议题在裁决前隔离。
3. 出题只打乱顺序，不提供保密性。请勿把同族变体当作独立用户。公开答案不能用于证明泛化能力。发布前对关键偏移逐条复核，不能用总分抵消。
4. 交互题的 source 是按顺序发送的用户消息列表，fixture 仅供测试主持人布置环境。逐轮记录实际回复、已展示版本、用户确认及调用日志。超出脚本的合理回答转人工复核。B1–B6 在未显式加载技能时测误触发。无日志时自动路由和自动调用均记未知。
5. 逐条对照 key.json 中的 criterion 与 [U1–U12](../docs/checklist.md)。四段、独立问句、确认过程分别判定。记录首次结果、原话短引、错误片段、影响、缺证和修复后结果。未知、漏答、失败分别统计，不能把未完成当成通过。

默认评分只处理 144 道候选题。68 个通过、68 个拒绝、8 个待核实。分母含未答，另看矩阵中的 missing 与 unknown。确证判对还需独立核验理由。54 条交互轨迹由实际宿主回放并评审，不能从参考答案推算表现。

See [host integration](../docs/host.md) and [evidence limits](../docs/uat-summary.md).

## Test a whole conversation · 对照整段对话

[八组新对话](dialogues.json)共 25 轮，独立于上面的 198 条记录。每组新开会话，按顺序发送用户原话，每次保留上轮回复。只给模型看技能正文和该组已有对话，别把参考答案放进提示。

把本地结果保存在 `.review/turns.jsonl`，每行都是三个值组成的 JSON 数组：从 1 开始的对话编号、该轮用户原话、助手实际回复。每组必须按顺序写全。执行：

```sh
python3 scripts/replay.py .review/turns.jsonl
```

The input format is one JSON array per line: [dialogue number, scripted user message, actual reply]. Use fresh context per dialogue. Include all 25 turns. The tool reports premature closing markers, five-field bodies, verbatim reuse after trimming line edges, and structurally valid previews with the expected version. It prints no conversation text. Missing turns invalidate the run. It cannot tell if the words preserved the user's meaning.

逐项读最后一句，检查三年前那张车票、含税上限、禁止上传和邮寄、猜测与事实、频率和收件人、去年那张照片、日期与票种、禁止公开催稿是否还在。正文复制正确也可能把原先的错误复制一遍。[本次结果](../docs/uat-summary.md)

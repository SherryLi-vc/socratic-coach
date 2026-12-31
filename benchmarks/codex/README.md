# 在全新 Codex 会话里检查技能

本目录放[模拟用户输入](messages.json)和[交付标准](checks.json)。输入是正常聊天，不能把预期答案、技能的路径、工具调用方式或“你正在被测试”发给模型。a、c、e、f 看能否自动触发，b、g 点名使用技能，d 只翻译。b 和 f 的第二轮必须问清要改哪一项。

## 复现一组

需要已登录的 Codex CLI、Python 3.9+ 和 Git。以下命令会新建测试目录、向你的 Codex 账户提交对话并使用额度。目录里会留下私人日志，包含路径和对话编号。只在你自己的终端运行，不要提交日志。默认回归测试不会调用 Codex。

在本仓库根目录运行。下面用 e 组做例子。每条消息单独调用一次，后续严格按新建会话的编号继续。

```sh
repo="$PWD"
lab="$(mktemp -d)"
git init -q "$lab/user"
git clone -q --no-local "$repo" "$lab/user/.agents/skills/socratic-coach"
cd "$lab/user"
python3 - "$repo" "$lab" <<'PY'
import json, pathlib, subprocess, sys
repo, lab = map(pathlib.Path, sys.argv[1:])
messages = json.loads((repo/"benchmarks/codex/messages.json").read_text(encoding="utf-8"))
session = None
for n, text in enumerate(messages["e"], 1):
    path = lab / f"livee{n}.jsonl"
    cmd = ["codex", "exec", "--json", "-s", "workspace-write"]
    if session:
        cmd.extend(["resume", session])
    with path.open("x") as output:
        subprocess.run(cmd + ["-"], input=text, text=True, stdout=output, check=True)
    current = json.loads(path.read_text().splitlines()[0])["thread_id"]
    if session and session != current:
        raise ValueError("会话中途改变")
    session = current
PY
python3 "$repo/scripts/check_cli.py" "$lab" live e
```

## 怎么判

- 发现和触发分开查。先从 Codex 的 `skills/list` 看项目中的技能是否启用。再看自然提问的执行记录，不能只凭回答像不像教练来判断。
- 逐条核对实际执行的脚本路径、退出状态、输入、调用次序、会话编号和版本。只去除首条显式调用的 `$socratic-coach `，其他文字逐字比对。检查工具只读取日志，绝不执行里面的命令。它只识别这里约定的单行 JSON 和带引号的 heredoc。不支持的调用格式记为无法核实。
- `exact` 统计逐字传入程序的用户消息。`literal` 统计与程序返回逐字相同的最终展示。`shown` 只容许 Markdown 行末多两个空格。另看目标、难处、尝试、最后问句和失效的条件。最后再对照用户原话读一次，词全在也可能说反了。
- 工具检查每轮最后一条助手消息。中途进度提示不算草稿。仅翻译那组另外读译文。真实日志不能当作经过认证的用户签名。固定题和少量实测都无法代表所有用户、客户端和模型。

## v0.7.1 实测记录

在空 Git 项目的 `.agents/skills/socratic-coach` 安装完整仓库。使用 Codex CLI 0.164.0 和当前账号列出的 gpt-6.1-terra。对话为测试新写，所有消息都通过 CLI 输入。每组新开会话，每轮由 Codex 自行决定是否调用脚本及如何分类。程序在会话外读取记录做核对，没有真人参与盲评。

v0.7.0 从 GitHub 安装，跑了 a、b、c、d。a、c 虽然自动调用了工具，却把求助的开场白当成目标。c 的最终展示还被自行改写。b 的日期和地区正确，但追问被补了一行说明。d 正确跳过。

第一次修复后在新会话重测 a、c，另跑 e、f、g、d。f 的选项多了一行空白。第二次修复把换行和撤回说明一并交给程序，在新会话重测 b、f。下面每组取最后一次实测，前一次未通过的结果不计入分母。所有实际分类还在最终代码上做了[离线重放](labels.json)。

| 核对项 | 结果 |
| --- | --- |
| 不写技能名，脚本实际运行 | 4/4 组 |
| 点名后脚本运行 | 2/2 组 |
| 只翻译，未调用脚本 | 1/1 组 |
| 原话按约定传入 | 23/23 条 |
| 命令成功，调用顺序和编号连续 | 38/38 次 |
| 原始展示逐字相同 | 9/23 轮 |
| 仅忽略 Markdown 换行空格后相同 | 23/23 轮 |
| 最终目标、难处、尝试、问句及定稿正文通过 | 6/6 组 |

这是一次针对上述场景的验证。a、b、c 用于发现问题和回归，e、f、g 在第一次修复后才运行，编写规则时已知输入。未测试桌面端自动发现、全局安装或其他模型的触发率。不要把少量样本的通过比例当成普遍成功率。

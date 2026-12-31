# socratic-coach

[![自动检查](https://github.com/SherryLi-vc/socratic-coach/actions/workflows/verify.yml/badge.svg?branch=main)](https://github.com/SherryLi-vc/socratic-coach/actions/workflows/verify.yml)
[![MIT](https://img.shields.io/github/license/SherryLi-vc/socratic-coach)](LICENSE)

**一个帮你把问题说清楚、再由你确认的 AI 提问助手。**

“推荐个笔记软件”背后，可能只是想找回三个月前记下的一个点子。如果你还说不清自己需要什么，它会先听你讲，再把真正要解决的事写成一句话。

- **一次只问一两件事**：只问那些会改变目标或难处的问题。
- **留住你的原意**：试过的办法不等于非用不可。没说过的事就写“未说明”。
- **最后一句由你定**：你能一起看到整理好的内容和问题。改了主意，就先看新版。
- **问清就停**：你决定要不要继续做方案。助手不会自己开始做方案。

## 快速开始

在你准备使用的项目根目录运行下面这条命令，装好后从同一个项目打开 Codex。

```sh
git clone https://github.com/SherryLi-vc/socratic-coach.git .agents/skills/socratic-coach
```

在 Codex 里新开对话，试着说：

> 帮我把问题问清楚。我想给外婆订一间民宿。楼梯太陡。只能周三入住。含税最多680元。

再说“可以，但日期改到周五”。看看它有没有保留“含税最多680元”。如果没有自动使用技能，在开头加上 `$socratic-coach`。

[English](README.md) · [看一段完整对话](docs/examples/01-xy-tool-request.md) · [试试四道小题](#试试四道小题)

## 中途改口，其他要求还在吗？

装好完整技能后，在支持运行 Python 3.9+ 的 Codex 等工具里直接用中文聊天。当前模型读懂你的话，随技能提供的程序记下改动。无需另装模型，也不用自己运行命令。

说“上限改为七百元”，只有一笔预算时直接改。有两笔费用时，助手会问你指哪一笔。最后看一眼草稿，说“定稿”就行。

[看看实际用法和临时记录](docs/chat.md) · [手动选择](docs/facts.md) · [单独使用本机模型](docs/auto.md)

## 一句话，意思差在哪儿？

你说“含税最多五百元”，后来改口说“上限改成八百元，还是含税”。

| 整理后的话 | 正好八百元能不能买？ |
|---|---|
| 加上税，最多花八百元。 | 能。保留了你的意思。 |
| 含税总价低于八百元。 | 不能。少算了刚好八百元的情况。 |

助手会把**背景、目标、试过的办法、卡在哪里**和最后要问的那句话一起给你看。你确认后，正文原样保留。[看看最后的样子](docs/examples/03-locked-final.md)

### 试试四道小题

[打开练习文件](docs/try.html)，在 GitHub 点右上角的下载图标，再用浏览器打开下载好的文件。可以离线使用，选择只留在页面里。

## 什么时候用？

- 想法很多，不知道从哪件事开始，可以看[这个例子](docs/examples/02-messy-thoughts.md)。
- 已经知道要解决什么，想一步步选方案，可以直接用 grill-me。
- 只是想翻译、改代码或找人听你说话，可以跳过这个助手。

<details>
<summary>其他安装方式和用法</summary>

Claude Code 用户可运行：

```sh
git clone https://github.com/SherryLi-vc/socratic-coach.git ~/.claude/skills/socratic-coach
```

Gemini CLI 用户也可运行：

```sh
gemini skills install https://github.com/SherryLi-vc/socratic-coach.git
```

想跨项目使用，可以把完整目录装到 `~/.agents/skills/socratic-coach`。文件夹名保留 `socratic-coach`。支持读取 [SKILL.md](SKILL.md) 的工具也可以直接复制技能。只用文字聊天无需 Python，自动核对需要完整目录和 Python。

Claude Code 可用 `/socratic-coach`，Cursor 可在斜杠菜单中查找。也可以说“帮我把问题问清楚”。能否自动启动取决于你用的工具。“/苏格拉底”和“/问清楚”是提示语。助手跟随当轮语言，语言不明时沿用工具默认语言，再回退到中文。

</details>

## 想看它做得怎么样？

[Codex 实测](benchmarks/codex/README.md) · [测试结果与局限](docs/uat-summary.md) · [公开题库](benchmarks/README.md) · [接入确认检查](docs/host.md) · [更新记录](CHANGELOG.md) · [MIT 许可](LICENSE)

# socratic-coach

[![Verify](https://github.com/SherryLi-vc/socratic-coach/actions/workflows/verify.yml/badge.svg?branch=main)](https://github.com/SherryLi-vc/socratic-coach/actions/workflows/verify.yml)
[![MIT](https://img.shields.io/github/license/SherryLi-vc/socratic-coach)](LICENSE)

**An AI coaching skill that helps you turn a vague idea into a question you approve.**

“Which notes app should I use?” might mean “How do I find an idea I wrote down three months ago?” When you know something is wrong but can't put it into words, the coach helps you explain it before anyone suggests a fix.

- **One or two questions at a time**: Each one should clarify what you want or what's getting in the way.
- **Your words matter**: A tool you tried stays an attempt. Missing details stay unknown.
- **You see the exact question**: Review the summary and question together. Change a detail and you get a fresh draft.
- **You choose what happens next**: The coach stops after confirmation and leaves the next step to you.

## Quick start

Install in the shared skills directory used by Codex and other compatible tools.

```sh
git clone https://github.com/SherryLi-vc/socratic-coach.git ~/.agents/skills/socratic-coach
```

Start a new Codex conversation and try this:

> $socratic-coach I want a different notes app, but I can't explain what's wrong with mine.

[简体中文](README.zh-CN.md) · [Sample conversation](docs/examples/01-xy-tool-request.md) · [Four quick exercises in Chinese](docs/try.html)

For the Chinese Skill, see the [Codex session checks](benchmarks/codex/README.md). If the host does not select the skill automatically, start your request with `$socratic-coach`.

## Keep a correction from erasing another requirement

For Chinese conversations, the complete skill uses your current chat model and a bundled Python helper. If two dates could fit, it asks which one you meant. No extra model or separate app is needed.

The host needs Python 3.9+, permission to run scripts and a shared temporary directory. The helper saves plain text there until you confirm or exit. Other languages and hosts without tool access use ordinary chat. [How it works](docs/chat.md) · [Manual editor](docs/facts.md) · [Standalone MLX option](docs/auto.md)

## What changes when you change your mind?

You set a budget of 500 including tax. Then you raise the limit to 800.

| Draft wording | Can you accept a quote of exactly 800? |
|---|---|
| Spend at most 800 including tax. | Yes. The boundary is intact. |
| Spend less than 800 including tax. | No. This rules out a valid quote. |

Review the **context, goal, attempts and blocker** alongside the question. Once you confirm, the coach should [keep the wording intact](docs/examples/03-locked-final.md). To try the exercises, download the HTML file above and open it locally. It works offline.

## When to use it

Bring a rough idea, a request for a tool or [several competing priorities](docs/examples/02-messy-thoughts.md). If you already know the problem and want to make design decisions, go straight to grill-me. Skip coaching for a clear implementation task, a translation or a conversation where you just want someone to listen.

<details>
<summary>Other ways to install and start</summary>

Claude Code:

```sh
git clone https://github.com/SherryLi-vc/socratic-coach.git ~/.claude/skills/socratic-coach
```

Gemini CLI:

```sh
gemini skills install https://github.com/SherryLi-vc/socratic-coach.git
```

For one project, place the folder under its `.agents/skills/` or `.claude/skills/`. Keep the folder name `socratic-coach`. Hosts that read [SKILL.md](SKILL.md) can load it directly. No Python required for ordinary coaching.

Use `/socratic-coach` in Claude Code or look in Cursor's slash menu. Automatic routing depends on the host. Chinese phrases such as `/苏格拉底` and `/问清楚` can prompt the skill. It follows the language of your latest turn, then the host default, then Chinese.

[Agent Skills](https://agentskills.io/specification) · [Codex](https://developers.openai.com/codex/skills) · [Claude Code](https://code.claude.com/docs/en/skills) · [Cursor](https://cursor.com/docs/context/skills) · [Gemini CLI](https://geminicli.com/docs/cli/skills/) · [OpenCode](https://opencode.ai/docs/skills/)

</details>

## Check the results

[What we tested](docs/uat-summary.md) · [Public exercises](benchmarks/README.md) · [Optional host checks](docs/host.md) · [Changes](CHANGELOG.md) · [MIT license](LICENSE)

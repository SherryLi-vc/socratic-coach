# Verification record · 验收记录

## 0.4.0

[Automated checks](https://github.com/SherryLi-vc/socratic-coach/actions/workflows/verify.yml) cover exact preview reuse, stale confirmation, edits, exit, example structure, source offsets, integer boundaries, local links, deck completeness and scoring regressions. [Reproduce locally](../benchmarks/README.md).

在 v0.3.0 的两条追问和一份草案上回放格式检查，发现三处缺进度及一处中文回复混用 X/Y 标签。旧版草案没有独立问句，按新版规则另记一项差异。新版示例已更新。上述是文档检查，不能用于估算用户对话中的错误率。

| Evidence | Status |
|---|---|
| Public synthetic fixtures | 198 records, provisional labels |
| Independent review of semantic labels | Pending |
| Live U1–U12 and routing trials across hosts | Not measured |
| User intent agreement and unseen holdout results | Not measured |

## Historical baseline

[Archived v0.3.0 summary](https://github.com/SherryLi-vc/socratic-coach/blob/v0.3.0/docs/uat-summary.md) reports role-play U1–U6 (6/6) and comparison B1–B5 (5/5) on 2026-10-29. Those historical comparison IDs are unrelated to the new routing negatives. The full internal report was not public. These results do not certify this version.

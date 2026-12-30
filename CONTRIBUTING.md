# 帮忙改进 socratic-coach

请用编出来的例子说明问题。列出你说了什么、期望保留什么、助手改错了哪一句。不要贴真实聊天、客户文件、身份信息或密钥。

改规则时，写一个应当通过的改写和一个应当拦住的改写。改对话时，保留中途改口和最终确认两步。运行以下检查，再提交改动。

```sh
python3 -m unittest discover -s tests -v
python3 scripts/benchmark.py count
```

Use synthetic examples. Describe the expected behavior and what went wrong. Include one allowed rewrite and one change of meaning. Keep raw conversations and credentials out of issues and commits. See [how to check answers](benchmarks/README.md).

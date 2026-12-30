"""Classify source clauses. A model never writes facts, commands or approvals."""
from pathlib import Path
import re

TYPES = {"A": "目标", "B": "难处", "C": "尝试", "D": "条件", "E": "修改", "F": "撤销"}


def request(sentence, facts=()):
    text = f"""请读这句话：“{sentence}”。说话者最想表达什么？
A. 想要实现的目标
B. 遇到的困难或不顺利的事
C. 做过的尝试
D. 要求、条件或背景
E. 更正之前说过的话
F. 取消之前的限制
根据“{sentence}”的意思，选择唯一正确的选项，只输出字母。"""
    if facts:
        history = "；".join(f.value for f in facts)
        text = "此前已记录：" + history + "。只判断新的一句。\n" + text
    return [{"role": "user", "content": text}]


def label(response):
    if not isinstance(response, str):
        return None
    match = re.fullmatch(r"([A-F])(?:[.。:：] *[一-龥、]*)?", response.strip())
    return TYPES[match[1]] if match else None


class LocalModel:
    """Optional MLX adapter. No automatic model download or API keys."""

    def __init__(self, directory):
        import os
        path = Path(directory).resolve(strict=True)
        if not (path / "config.json").is_file():
            raise ValueError("请指定已有的本地 MLX 模型文件夹。")
        os.environ["HF_HUB_OFFLINE"] = "1"
        from mlx_lm import load
        self.model, self.tokenizer = load(str(path))

        tokens = [self.tokenizer.encode(letter, add_special_tokens=False) for letter in TYPES]
        if any(len(ids) != 1 for ids in tokens) or len({ids[0] for ids in tokens}) != len(TYPES):
            raise ValueError("模型必须支持单个字母标签。")
        self.allowed = [ids[0] for ids in tokens]

    def sampler(self, scores):
        import mlx.core as mx
        ids = mx.array(self.allowed)
        best = mx.argmax(mx.take(scores, ids, axis=-1), axis=-1)
        return mx.take(ids, best)

    def __call__(self, messages):
        from mlx_lm import generate
        prompt = self.tokenizer.apply_chat_template(
            messages, tokenize=True, add_generation_prompt=True, enable_thinking=False)
        return generate(self.model, self.tokenizer, prompt=prompt, max_tokens=1,
                        sampler=self.sampler, verbose=False)

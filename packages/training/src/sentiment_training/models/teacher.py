"""Teacher 模型：hfl/chinese-roberta-wwm-ext 微调封装。"""

from __future__ import annotations

from transformers import BertForSequenceClassification, BertTokenizerFast

from sentiment_training.config import ID2LABEL, LABEL2ID, NUM_LABELS


def build_teacher_model(
    model_name: str = "hfl/chinese-roberta-wwm-ext",
) -> tuple[BertForSequenceClassification, BertTokenizerFast]:
    """
    加载预训练模型和 tokenizer，配置三分类头。

    Returns:
        (model, tokenizer)
    """
    tokenizer = BertTokenizerFast.from_pretrained(model_name)

    model = BertForSequenceClassification.from_pretrained(
        model_name,
        num_labels=NUM_LABELS,
        id2label=ID2LABEL,
        label2id=LABEL2ID,
        # 忽略 size mismatch（classifier head 随机初始化）
        ignore_mismatched_sizes=True,
    )

    total_params = sum(p.numel() for p in model.parameters())
    trainable_params = sum(p.numel() for p in model.parameters() if p.requires_grad)
    print(f"Teacher 参数量: {total_params:,} (可训练: {trainable_params:,})")

    return model, tokenizer

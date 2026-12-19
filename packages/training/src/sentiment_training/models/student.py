"""Student 模型：4 层 BERT-tiny，用于知识蒸馏目标。"""

from __future__ import annotations

from transformers import BertConfig, BertForSequenceClassification

from sentiment_training.config import ID2LABEL, LABEL2ID, NUM_LABELS, StudentArchConfig


def build_student_model(
    arch: StudentArchConfig | None = None,
) -> BertForSequenceClassification:
    """
    构建 Student BERT-tiny 模型（随机初始化，蒸馏前使用）。

    架构对比：
      Teacher  12层, hidden=768, heads=12, intermediate=3072
      Student   4层, hidden=256, heads=4,  intermediate=1024

    Args:
        arch: StudentArchConfig，None 则使用默认配置

    Returns:
        BertForSequenceClassification（随机初始化）
    """
    if arch is None:
        arch = StudentArchConfig()

    config = BertConfig(
        vocab_size=arch.vocab_size,
        hidden_size=arch.hidden_size,
        num_hidden_layers=arch.num_hidden_layers,
        num_attention_heads=arch.num_attention_heads,
        intermediate_size=arch.intermediate_size,
        hidden_dropout_prob=arch.hidden_dropout_prob,
        attention_probs_dropout_prob=arch.attention_probs_dropout_prob,
        max_position_embeddings=arch.max_position_embeddings,
        type_vocab_size=arch.type_vocab_size,
        num_labels=NUM_LABELS,
        id2label=ID2LABEL,
        label2id=LABEL2ID,
    )

    model = BertForSequenceClassification(config)

    total_params = sum(p.numel() for p in model.parameters())
    print(f"Student 参数量: {total_params:,}")
    print(f"  架构: {arch.num_hidden_layers}层 | hidden={arch.hidden_size} | heads={arch.num_attention_heads}")

    return model

"""Teacher 微调 Trainer：支持类别权重 + 自定义评估指标。"""

from __future__ import annotations

from typing import Dict, Optional, Tuple

import numpy as np
import torch
import torch.nn as nn
from transformers import EvalPrediction, Trainer, TrainingArguments

from sentiment_training.evaluation.metrics import compute_metrics


class WeightedLossTrainer(Trainer):
    """
    在 HuggingFace Trainer 基础上增加类别权重支持。

    使用场景：负面类样本相对较少，需要上调权重以提升负面 recall。
    """

    def __init__(self, class_weights: Optional[list] = None, **kwargs):
        super().__init__(**kwargs)
        if class_weights is not None:
            self.class_weights = torch.tensor(class_weights, dtype=torch.float)
        else:
            self.class_weights = None

    def compute_loss(
        self,
        model: nn.Module,
        inputs: Dict[str, torch.Tensor],
        return_outputs: bool = False,
        **kwargs,
    ) -> torch.Tensor | Tuple[torch.Tensor, ...]:
        labels = inputs.pop("labels")
        outputs = model(**inputs)
        logits = outputs.logits

        if self.class_weights is not None:
            weights = self.class_weights.to(logits.device)
            loss_fn = nn.CrossEntropyLoss(weight=weights)
        else:
            loss_fn = nn.CrossEntropyLoss()

        loss = loss_fn(logits, labels)
        return (loss, outputs) if return_outputs else loss


# ── 便捷工厂 ──────────────────────────────────────────────────────────────────

def SentimentTrainer(
    model,
    args: TrainingArguments,
    train_dataset,
    eval_dataset,
    class_weights: Optional[list] = None,
) -> WeightedLossTrainer:
    """创建 Teacher 训练器。"""

    def _compute_metrics(eval_pred: EvalPrediction) -> Dict[str, float]:
        logits, labels = eval_pred
        preds = np.argmax(logits, axis=-1)
        return compute_metrics(labels, preds)

    return WeightedLossTrainer(
        class_weights=class_weights,
        model=model,
        args=args,
        train_dataset=train_dataset,
        eval_dataset=eval_dataset,
        compute_metrics=_compute_metrics,
    )

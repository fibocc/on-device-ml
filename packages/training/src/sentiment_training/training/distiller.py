"""
知识蒸馏训练器。

蒸馏 Loss：
  L = alpha * KL(student_soft || teacher_soft) * T^2
    + (1 - alpha) * CE(student_logits, hard_labels, weight)

  alpha=0.7：主要从 teacher 的软分布学习（70%），硬标签学习 30%
  T=4.0：温度系数，软化概率分布，让 student 学到更多暗知识
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.optim import AdamW
from torch.utils.data import DataLoader
from tqdm import tqdm
from transformers import get_linear_schedule_with_warmup

from sentiment_training.evaluation.metrics import compute_metrics


def distillation_loss(
    student_logits: torch.Tensor,
    teacher_logits: torch.Tensor,
    hard_labels: torch.Tensor,
    temperature: float = 4.0,
    alpha: float = 0.7,
    class_weights: Optional[torch.Tensor] = None,
) -> torch.Tensor:
    """
    计算知识蒸馏损失。

    Args:
        student_logits: Student 模型输出 [B, num_classes]
        teacher_logits: Teacher 模型输出 [B, num_classes]（no_grad）
        hard_labels:    真实标签 [B]
        temperature:    蒸馏温度
        alpha:          软标签权重（0.7 = 70% 来自 teacher）
        class_weights:  类别权重张量 [num_classes]

    Returns:
        scalar loss
    """
    # 软标签损失（KL 散度）
    soft_student = F.log_softmax(student_logits / temperature, dim=-1)
    soft_teacher = F.softmax(teacher_logits / temperature, dim=-1)
    soft_loss = F.kl_div(soft_student, soft_teacher, reduction="batchmean") * (temperature ** 2)

    # 硬标签损失（加权 CE）
    ce_fn = nn.CrossEntropyLoss(weight=class_weights)
    hard_loss = ce_fn(student_logits, hard_labels)

    return alpha * soft_loss + (1.0 - alpha) * hard_loss


class DistillationTrainer:
    """手写蒸馏训练器（不依赖 HuggingFace Trainer）。"""

    def __init__(
        self,
        teacher: nn.Module,
        student: nn.Module,
        train_loader: DataLoader,
        val_loader: DataLoader,
        temperature: float = 4.0,
        alpha: float = 0.7,
        class_weights: Optional[List[float]] = None,
        learning_rate: float = 5e-4,
        weight_decay: float = 0.01,
        num_epochs: int = 10,
        warmup_ratio: float = 0.05,
        output_dir: str = "artifacts/student",
        device: Optional[str] = None,
    ) -> None:
        self.teacher = teacher
        self.student = student
        self.train_loader = train_loader
        self.val_loader = val_loader
        self.temperature = temperature
        self.alpha = alpha
        self.num_epochs = num_epochs
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

        # 设备：优先 CUDA → MPS（Apple Silicon）→ CPU
        if device:
            self.device = torch.device(device)
        elif torch.cuda.is_available():
            self.device = torch.device("cuda")
        elif torch.backends.mps.is_available():
            self.device = torch.device("mps")
        else:
            self.device = torch.device("cpu")
        print(f"蒸馏设备: {self.device}")

        # 类别权重
        if class_weights:
            self.class_weights = torch.tensor(class_weights, dtype=torch.float).to(self.device)
        else:
            self.class_weights = None

        # Teacher 固定，不更新梯度
        self.teacher.to(self.device).eval()
        for param in self.teacher.parameters():
            param.requires_grad_(False)

        self.student.to(self.device)

        # 优化器
        self.optimizer = AdamW(
            self.student.parameters(),
            lr=learning_rate,
            weight_decay=weight_decay,
        )

        total_steps = len(train_loader) * num_epochs
        warmup_steps = int(total_steps * warmup_ratio)
        self.scheduler = get_linear_schedule_with_warmup(
            self.optimizer,
            num_warmup_steps=warmup_steps,
            num_training_steps=total_steps,
        )

        self.best_f1_negative = float("-inf")
        self.history: List[Dict] = []

    def train(self) -> Dict:
        """执行完整蒸馏训练，返回最优 epoch 的 metrics。"""
        print(f"\n开始蒸馏训练，共 {self.num_epochs} epochs...")

        for epoch in range(1, self.num_epochs + 1):
            t0 = time.time()
            train_loss = self._train_epoch()
            val_metrics = self._evaluate()
            elapsed = time.time() - t0

            f1_neg = val_metrics.get("f1_negative", 0.0)
            print(
                f"Epoch {epoch:2d}/{self.num_epochs} | "
                f"loss={train_loss:.4f} | "
                f"F1@neg={f1_neg:.4f} | "
                f"P@neg={val_metrics.get('precision_negative', 0):.4f} | "
                f"R@neg={val_metrics.get('recall_negative', 0):.4f} | "
                f"{elapsed:.1f}s"
            )

            record = {"epoch": epoch, "train_loss": train_loss, **val_metrics}
            self.history.append(record)

            # 保存最优 checkpoint
            if f1_neg > self.best_f1_negative:
                self.best_f1_negative = f1_neg
                self._save_checkpoint("best_model.pt")
                print(f"  ✅ 新最优 F1@负面: {f1_neg:.4f}，已保存")

        print(f"\n训练完成。最优 F1@负面: {self.best_f1_negative:.4f}")
        return self.history[-1]

    def _train_epoch(self) -> float:
        self.student.train()
        total_loss = 0.0

        for batch in tqdm(self.train_loader, desc="训练中", leave=False):
            input_ids = batch["input_ids"].to(self.device)
            attention_mask = batch["attention_mask"].to(self.device)
            labels = batch["labels"].to(self.device)

            # Teacher 推理（no_grad）
            with torch.no_grad():
                teacher_out = self.teacher(
                    input_ids=input_ids, attention_mask=attention_mask
                )

            # Student 推理
            student_out = self.student(
                input_ids=input_ids, attention_mask=attention_mask
            )

            loss = distillation_loss(
                student_logits=student_out.logits,
                teacher_logits=teacher_out.logits,
                hard_labels=labels,
                temperature=self.temperature,
                alpha=self.alpha,
                class_weights=self.class_weights,
            )

            self.optimizer.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(self.student.parameters(), max_norm=1.0)
            self.optimizer.step()
            self.scheduler.step()

            total_loss += loss.item()

        return total_loss / len(self.train_loader)

    def _evaluate(self) -> Dict[str, float]:
        self.student.eval()
        all_preds, all_labels = [], []

        with torch.no_grad():
            for batch in self.val_loader:
                input_ids = batch["input_ids"].to(self.device)
                attention_mask = batch["attention_mask"].to(self.device)
                labels = batch["labels"].cpu().numpy()

                logits = self.student(
                    input_ids=input_ids, attention_mask=attention_mask
                ).logits
                preds = logits.argmax(dim=-1).cpu().numpy()

                all_preds.extend(preds)
                all_labels.extend(labels)

        return compute_metrics(np.array(all_labels), np.array(all_preds))

    def _save_checkpoint(self, filename: str) -> None:
        path = self.output_dir / filename
        torch.save(self.student.state_dict(), path)

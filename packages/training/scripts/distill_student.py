#!/usr/bin/env python3
"""
Student 模型知识蒸馏脚本。

用法：
    python scripts/distill_student.py --config configs/distill_config.yaml
"""

import argparse
import sys
from pathlib import Path

import pandas as pd
import torch
from torch.utils.data import DataLoader
from transformers import BertForSequenceClassification, BertTokenizerFast

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from sentiment_training.config import StudentArchConfig, load_config
from sentiment_training.data import BertDataset, collate_fn
from sentiment_training.evaluation import save_experiment_result
from sentiment_training.models import build_student_model
from sentiment_training.training import DistillationTrainer


def main():
    parser = argparse.ArgumentParser(description="知识蒸馏训练")
    parser.add_argument("--config", default="configs/distill_config.yaml")
    args = parser.parse_args()

    cfg = load_config(args.config)
    data_cfg    = cfg["data"]
    distill_cfg = cfg["distillation"]
    train_cfg   = cfg["training"]
    student_cfg = cfg["student"]
    teacher_cfg = cfg["teacher"]

    print(f"蒸馏配置: T={distill_cfg['temperature']}, alpha={distill_cfg['alpha']}")

    # 1. 加载 Teacher（微调后）
    teacher_path = teacher_cfg["checkpoint"]
    print(f"加载 Teacher: {teacher_path}")
    teacher = BertForSequenceClassification.from_pretrained(teacher_path)

    # tokenizer 使用 teacher 的
    tokenizer = BertTokenizerFast.from_pretrained(teacher_path)

    # 顺便保存 vocab 供 export 使用
    artifacts_dir = Path(train_cfg["output_dir"])
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    tokenizer.save_pretrained(str(artifacts_dir))

    # 2. 构建 Student
    arch = StudentArchConfig(**{
        k: v for k, v in student_cfg.items()
        if k in StudentArchConfig.__dataclass_fields__
    })
    student = build_student_model(arch)

    # 3. 数据集
    train_df = pd.read_csv(data_cfg["train_path"])
    val_df   = pd.read_csv(data_cfg["val_path"])

    train_dataset = BertDataset(train_df, tokenizer, max_length=data_cfg["max_length"])
    val_dataset   = BertDataset(val_df,   tokenizer, max_length=data_cfg["max_length"])

    train_loader = DataLoader(
        train_dataset,
        batch_size=train_cfg["per_device_train_batch"],
        shuffle=True,
        collate_fn=collate_fn,
        num_workers=train_cfg.get("dataloader_num_workers", 0),
        pin_memory=torch.cuda.is_available(),
    )
    val_loader = DataLoader(
        val_dataset,
        batch_size=train_cfg["per_device_eval_batch"],
        shuffle=False,
        collate_fn=collate_fn,
    )

    # 4. 蒸馏训练
    distiller = DistillationTrainer(
        teacher=teacher,
        student=student,
        train_loader=train_loader,
        val_loader=val_loader,
        temperature=distill_cfg["temperature"],
        alpha=distill_cfg["alpha"],
        class_weights=distill_cfg.get("class_weights"),
        learning_rate=train_cfg["learning_rate"],
        weight_decay=train_cfg.get("weight_decay", 0.01),
        num_epochs=train_cfg["num_train_epochs"],
        output_dir=train_cfg["output_dir"],
    )

    final_metrics = distiller.train()

    # 5. 保存实验留痕
    exp_name = cfg.get("logging", {}).get("experiment_name", "student-distill")
    save_experiment_result(
        metrics=final_metrics,
        config=cfg,
        experiment_name=exp_name,
    )

    print(f"\n蒸馏完成。F1@负面: {final_metrics.get('f1_negative', 0):.4f}")


if __name__ == "__main__":
    main()

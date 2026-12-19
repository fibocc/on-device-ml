"""
sentiment_training
~~~~~~~~~~~~~~~~~~
Text sentiment model training pipeline for iOS Core ML deployment.

Pipeline stages:
  1. data.prepare   — data cleaning, labeling, balancing
  2. models/        — teacher (RoBERTa-wwm) + student (BERT-tiny-4L)
  3. training/      — fine-tuning + knowledge distillation
  4. evaluation/    — metrics and experiment logging
  5. export/        — PyTorch → Core ML with optional quantization
"""

__version__ = "0.1.0"
__all__ = ["__version__"]

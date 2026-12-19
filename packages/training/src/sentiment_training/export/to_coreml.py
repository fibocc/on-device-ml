"""
模型导出：PyTorch → ONNX → Core ML（INT8 量化）。

产物：
  artifacts/SentimentClassifier.mlpackage  （随 Xcode 项目打包）
  artifacts/bert_vocab.json                （Swift Tokenizer 加载）
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

import coremltools as ct
import torch
from transformers import BertConfig, BertForSequenceClassification, BertTokenizerFast

from sentiment_training.config import ExportConfig, ID2LABEL, LABEL2ID, NUM_LABELS


# ── Step 1: 加载模型 ──────────────────────────────────────────────────────────

def load_student(checkpoint_path: str, arch_config_path: Optional[str] = None) -> BertForSequenceClassification:
    """从 checkpoint 加载 Student 模型。"""
    # 尝试从 checkpoint 目录加载配置
    ckpt_dir = Path(checkpoint_path).parent
    config_path = ckpt_dir / "config.json"

    if config_path.exists():
        config = BertConfig.from_pretrained(str(ckpt_dir))
    else:
        config = BertConfig(
            vocab_size=21128,
            hidden_size=256,
            num_hidden_layers=4,
            num_attention_heads=4,
            intermediate_size=1024,
            num_labels=NUM_LABELS,
            id2label=ID2LABEL,
            label2id=LABEL2ID,
        )

    # 强制 eager attention：coremltools 无法处理 SDPA（Scaled Dot Product Attention）
    config._attn_implementation = "eager"

    model = BertForSequenceClassification(config)
    state_dict = torch.load(checkpoint_path, map_location="cpu", weights_only=True)
    model.load_state_dict(state_dict)
    model.eval()
    print(f"Student 模型加载成功: {checkpoint_path}")
    return model


# ── Step 2: PyTorch → ONNX ───────────────────────────────────────────────────

def export_to_onnx(
    model: BertForSequenceClassification,
    onnx_path: str,
    max_length: int = 128,
    opset: int = 17,
) -> None:
    """将 PyTorch 模型导出为 ONNX 格式。"""
    dummy_input_ids = torch.zeros(1, max_length, dtype=torch.long)
    dummy_attention_mask = torch.zeros(1, max_length, dtype=torch.long)

    torch.onnx.export(
        model,
        args=(dummy_input_ids, dummy_attention_mask),
        f=onnx_path,
        opset_version=opset,
        input_names=["input_ids", "attention_mask"],
        output_names=["logits"],
        dynamic_axes={
            "input_ids":      {0: "batch_size", 1: "sequence_length"},
            "attention_mask": {0: "batch_size", 1: "sequence_length"},
            "logits":         {0: "batch_size"},
        },
        do_constant_folding=True,
    )
    print(f"ONNX 导出成功: {onnx_path}")

    # 验证 ONNX 模型
    import onnx
    onnx_model = onnx.load(onnx_path)
    onnx.checker.check_model(onnx_model)
    print("ONNX 模型验证通过")


# ── Step 3: PyTorch → TorchScript → Core ML ─────────────────────────────────
# coremltools 7+ 已移除 ONNX 支持，直接走 PyTorch → Core ML

def pytorch_to_coreml(
    model: BertForSequenceClassification,
    output_path: str,
    max_length: int = 128,
    minimum_deployment_target: str = "iOS16",
    compute_units: str = "ALL",
    metadata: Optional[dict] = None,
) -> ct.models.MLModel:
    """PyTorch → TorchScript → Core ML（coremltools 7+ 推荐路径）。"""
    target_map = {
        "iOS16": ct.target.iOS16,
        "iOS17": ct.target.iOS17,
        "iOS15": ct.target.iOS15,
    }
    units_map = {
        "ALL":         ct.ComputeUnit.ALL,
        "CPU_ONLY":    ct.ComputeUnit.CPU_ONLY,
        "CPU_AND_GPU": ct.ComputeUnit.CPU_AND_GPU,
    }

    model.eval()
    # TorchScript trace（CPU，避免 MPS 算子兼容问题）
    dummy_ids  = torch.zeros(1, max_length, dtype=torch.long)
    dummy_mask = torch.zeros(1, max_length, dtype=torch.long)

    class _Wrapper(torch.nn.Module):
        """
        只返回 logits，并预注册固定 position_ids。
        coremltools 9.x 无法处理 BERT embedding 动态生成 position_ids 时的 int cast，
        通过传入预先建好的常量 position_ids 绕过该 bug。
        """
        def __init__(self, m, seq_len):
            super().__init__()
            self.m = m
            self.register_buffer(
                "position_ids",
                torch.arange(seq_len, dtype=torch.long).unsqueeze(0),  # [1, seq_len]
            )

        def forward(self, input_ids, attention_mask):
            return self.m(
                input_ids=input_ids,
                attention_mask=attention_mask,
                position_ids=self.position_ids,
            ).logits

    wrapped = _Wrapper(model.cpu(), seq_len=max_length)
    with torch.no_grad():
        traced = torch.jit.trace(wrapped, (dummy_ids, dummy_mask))

    mlmodel = ct.convert(
        traced,
        inputs=[
            ct.TensorType(name="input_ids",      shape=(1, max_length), dtype=int),
            ct.TensorType(name="attention_mask",  shape=(1, max_length), dtype=int),
        ],
        outputs=[
            ct.TensorType(name="logits"),
        ],
        minimum_deployment_target=target_map.get(minimum_deployment_target, ct.target.iOS16),
        compute_units=units_map.get(compute_units, ct.ComputeUnit.ALL),
    )

    # 写入元数据
    if metadata:
        mlmodel.short_description = metadata.get("short_description", "Sentiment classifier")
        mlmodel.author = metadata.get("author", "")
        mlmodel.version = metadata.get("version", "1.0.0")
        mlmodel.license = metadata.get("license", "")
        # 写入自定义用户信息（iOS 侧可读取）
        spec = mlmodel.get_spec()
        desc = spec.description.metadata
        desc.userDefined["labels"] = json.dumps(["negative", "neutral", "positive"])
        desc.userDefined["max_length"] = str(max_length)
        import coremltools.proto.Model_pb2 as _Model_pb2  # noqa: F401
        mlmodel = ct.models.MLModel(spec, weights_dir=mlmodel.weights_dir if hasattr(mlmodel, "weights_dir") else None)

    print(f"Core ML 转换成功: {output_path}")
    return mlmodel


# ── Step 4: INT8 量化 ─────────────────────────────────────────────────────────

def quantize_coreml(
    mlmodel: ct.models.MLModel,
    output_path: str,
    dtype: str = "int8",
    granularity: str = "per_channel",  # per_block 需要 iOS18+，per_channel 兼容 iOS16
    block_size: int = 32,
) -> ct.models.MLModel:
    """对 Core ML 模型进行 INT8 量化，约缩减 3-4x 体积。"""
    op_config = ct.optimize.coreml.OptimizationConfig(
        global_config=ct.optimize.coreml.OpLinearQuantizerConfig(
            mode="linear_symmetric",
            dtype=dtype,
            granularity=granularity,
        )
    )
    quantized = ct.optimize.coreml.linear_quantize_weights(mlmodel, config=op_config)
    quantized.save(output_path)

    # 打印体积
    import os
    size_mb = sum(
        os.path.getsize(os.path.join(dirpath, f))
        for dirpath, _, files in os.walk(output_path)
        for f in files
    ) / 1024 / 1024
    print(f"量化完成: {output_path} ({size_mb:.2f} MB)")
    return quantized


# ── Step 5: 导出 vocab ────────────────────────────────────────────────────────

def export_vocab(
    tokenizer_name_or_path: str,
    output_path: str,
) -> None:
    """导出 BERT vocab 为 JSON，供 Swift Tokenizer 加载。"""
    tokenizer = BertTokenizerFast.from_pretrained(tokenizer_name_or_path)
    vocab = tokenizer.vocab  # {token: id}
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(vocab, f, ensure_ascii=False, indent=None)
    print(f"Vocab 导出成功: {output_path} ({len(vocab)} tokens)")


# ── 完整导出流水线 ─────────────────────────────────────────────────────────────

def export_pipeline(cfg: ExportConfig, tokenizer_path: str = "hfl/chinese-roberta-wwm-ext") -> None:
    """
    一键执行完整导出流水线：
      PyTorch checkpoint → ONNX → Core ML → INT8 量化 → vocab JSON
    """
    print("\n📦 开始 Core ML 导出流水线")
    print("=" * 50)

    # 确保输出目录存在
    Path(cfg.onnx_path).parent.mkdir(parents=True, exist_ok=True)
    Path(cfg.coreml_output_path).parent.mkdir(parents=True, exist_ok=True)

    # 1. 加载模型
    print("\n[1/4] 加载 Student 模型...")
    model = load_student(cfg.onnx_path.replace(".onnx", ".pt").replace("artifacts/", cfg.onnx_path.split("/")[0] + "/"))
    # 实际路径从 cfg.input.checkpoint 读取
    # 此处简化，实际调用方会传入正确路径

    # 2. 导出 ONNX
    print("\n[2/4] 导出 ONNX...")
    export_to_onnx(model, cfg.onnx_path)

    # 3. 转换 Core ML
    print("\n[3/4] 转换 Core ML...")
    mlmodel = onnx_to_coreml(
        onnx_path=cfg.onnx_path,
        output_path=cfg.coreml_output_path,
        minimum_deployment_target=cfg.minimum_deployment_target,
        compute_units=cfg.compute_units,
        metadata={
            "short_description": "Text sentiment classifier (negative/neutral/positive)",
            "version": "1.0.0",
        },
    )

    # 4. 量化
    if cfg.quantization_enabled:
        print("\n[4/4] INT8 量化...")
        quantize_coreml(mlmodel, cfg.coreml_output_path, dtype=cfg.quantization_dtype)
    else:
        mlmodel.save(cfg.coreml_output_path)

    # 5. 导出 vocab
    print("\n[5/5] 导出 vocab...")
    export_vocab(tokenizer_path, cfg.vocab_output_path)

    print("\n✅ 导出完成！")
    print(f"   模型：{cfg.coreml_output_path}")
    print(f"   词表：{cfg.vocab_output_path}")
    print("\n将以上两个文件复制到 应用的 Xcode target。")

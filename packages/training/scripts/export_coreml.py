#!/usr/bin/env python3
"""
Core ML 导出脚本。

用法：
    python scripts/export_coreml.py --config configs/export_config.yaml
"""

import argparse
import sys
from pathlib import Path

import torch

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from sentiment_training.config import ExportConfig, load_config
from sentiment_training.export.to_coreml import (
    export_vocab,
    load_student,
    pytorch_to_coreml,
    quantize_coreml,
)


def main():
    parser = argparse.ArgumentParser(description="导出 Core ML 模型")
    parser.add_argument("--config", default="configs/export_config.yaml")
    args = parser.parse_args()

    raw = load_config(args.config)
    inp = raw["input"]
    exp = raw["export"]
    cml = raw["coreml"]
    qtz = raw["quantization"]
    meta = raw.get("metadata", {})

    # Step 1: 加载模型
    print("\n[1/4] 加载 Student 模型...")
    model = load_student(inp["checkpoint"])

    # Step 2: PyTorch → TorchScript → Core ML（跳过 ONNX，coremltools 9+ 不支持 ONNX）
    print("\n[2/3] PyTorch → Core ML...")
    Path(cml["output_path"]).parent.mkdir(parents=True, exist_ok=True)
    mlmodel = pytorch_to_coreml(
        model=model,
        output_path=cml["output_path"],
        max_length=inp["max_length"],
        minimum_deployment_target=cml["minimum_deployment_target"],
        compute_units=cml["compute_units"],
        metadata=meta,
    )

    # Step 3: 量化
    print("\n[3/3] INT8 量化...")
    Path(cml["output_path"]).parent.mkdir(parents=True, exist_ok=True)
    if qtz["enabled"]:
        quantize_coreml(mlmodel, cml["output_path"], dtype=qtz["dtype"], block_size=qtz["block_size"])
    else:
        mlmodel.save(cml["output_path"])

    # Step 5: 导出 vocab
    print("\n[5/5] 导出 vocab...")
    export_vocab(inp["vocab_path"], cml["vocab_output_path"])

    print("\n" + "=" * 50)
    print("✅ 导出完成！")
    print(f"\n📁 产物：")
    print(f"   {cml['output_path']}")
    print(f"   {cml['vocab_output_path']}")
    print("\n📋 集成步骤：")
    print("   将模型和词表添加到应用的 Xcode target，参考 packages/ios-module/README.md。")


if __name__ == "__main__":
    main()

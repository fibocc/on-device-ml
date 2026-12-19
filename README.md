# on-device-ml

中文文本情感分类参考工程。训练侧微调 Teacher，再蒸馏出小型 Student。部署侧把模型转换为 Core ML，由 iOS 原生模块在设备上推理，React Native 提供调用接口和本地词典降级。

| 目录 | 内容 |
|---|---|
| [训练](packages/training/README.md) | 数据预处理、训练、蒸馏、评估和导出 |
| [iOS](packages/ios-module/README.md) | Swift 分词器与 Core ML 推理桥接 |
| [React Native](packages/rn-service/README.md) | 服务层与接入示例 |
| [架构](docs/architecture.md) | 训练与推理链路 |
| [推理框架选型](docs/on-device-inference-runtime-landscape.md) | Core ML、MNN、TNN、ncnn 等框架对比 |

## 运行数据预处理

```sh
cd packages/training
python -m venv .venv
source .venv/bin/activate
python -m pip install -e "."
make prepare
```

默认输入是[合成示例](packages/training/examples/synthetic_reviews.csv)，可用于验证三分类数据格式和切分流程。第三方训练数据、模型权重和评估结果由使用方自行准备或生成。

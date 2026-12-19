# 训练与端侧推理

```mermaid
flowchart LR
    Data["带标签的文本 CSV"] --> Split["清洗、类别均衡与分层切分"]
    Split --> Teacher["微调 Teacher"]
    Split --> Student["训练 Student"]
    Teacher -->|"软标签分布"| Student
    Student --> Eval["在独立测试集上评估"]
    Eval --> Export["导出 Core ML 模型与词表"]
    Export --> Native["Swift 分词与 Core ML 推理"]
    RN["React Native 应用"] --> Native
    Native -->|"标签与分数"| RN
    RN -->|"原生模块缺失或调用失败"| Fallback["本地词典"]
```

- Teacher 微调后，Student 通过温度缩放后的 Teacher 分布和人工标签学习。用独立测试集检查各类别的 precision、recall 和 F1。
- 导出脚本将 PyTorch 模型转换为 Core ML，可配置权重量化。模型包和对应的分词词表一起交付。
- Swift 构造 token IDs 和 attention mask，再读取分类 logits。模型未加载时 Swift 使用简易词典，原生模块缺失或调用失败时 React Native 使用本地词典。由调用方决定如何使用分类结果。
- Swift 分词器采用简化的字符级实现。接入前应使用目标语言、标点及混合文本核对训练端与设备端的 token IDs 和 mask，并在目标设备测量模型质量和延迟。

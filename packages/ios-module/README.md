# iOS Core ML 模块

将 `Sources/` 下的 Swift 与 Objective-C 文件添加到 React Native iOS 应用的 Xcode target。通过应用的 Objective-C bridging header 引入 `<React/RCTBridgeModule.h>`，使 Swift 可使用 React Native 的 Promise 类型。

将[训练导出](../training/README.md)生成的 `SentimentClassifier.mlpackage` 和 `bert_vocab.json` 添加到同一个 target。Xcode 编译模型后，模块从应用资源加载 `SentimentClassifier.mlmodelc`。

```typescript
const { OnDeviceSentimentModule } = NativeModules;
await OnDeviceSentimentModule.initialize();
const result = await OnDeviceSentimentModule.analyze('这个设计用起来很方便');
```

结果包含 `label`、`confidence`、`scores`、`latencyMs`（有实测值时）与 `fallback`。模型标签按负面、中性、正面排列。Swift 分词器是简化的中文字符级示例，接入时需验证与训练端分词一致。

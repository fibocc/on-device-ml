# @on-device-ml/rn-service

React Native 文本情感分析服务。将本包接入 React Native 项目，并按 [iOS 集成说明](../ios-module/README.md) 注册原生模块和模型资源。其他平台、原生模块不可用或调用失败时，服务使用本地示例词典。

```typescript
import { SentimentService } from '@on-device-ml/rn-service';

const service = SentimentService.getInstance();
await service.init();
const result = await service.analyzeOnSubmit('这个设计用起来很方便');
console.log(result.label, result.scores);
```

`result.fallback` 表示使用了词典规则。词典分数是启发式估计，由调用方自行决定怎样使用。

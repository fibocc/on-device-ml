# 端侧小模型推理框架全景与选型

> 主题：端侧小模型、端智能与边缘推理<br>
> 适用任务：图像分类、目标检测、分割、OCR、姿态估计、音频处理与小型 NLP<br>
> 不在本文范围：LLM、浏览器推理、MCU/TinyML

## 摘要

端侧推理选型不能只比较框架名称。一个完整方案通常包含模型表达、推理 Runtime、计算后端和芯片厂商 SDK 四层，不同产品可能位于不同层级。

对于 Android/iOS 端侧小模型，建议首轮 Benchmark 覆盖：

- 通用 Runtime：**LiteRT、ONNX Runtime Mobile、MNN、ncnn、ExecuTorch**；
- 平台原生基线：**Core ML**；
- Snapdragon NPU 基线：**Qualcomm QNN**。

这组候选覆盖了 Android/iOS、CPU/GPU/NPU、ONNX/PyTorch/TFLite 以及国内外主流移动端生态。最终决策必须基于相同模型、相同设备和相同精度的实测结果，不能直接引用不同厂商各自发布的性能数据横向排名。

---

## 1. 核心结论

### 1.1 先区分四个技术层级

| 层级 | 作用 | 常见方案 |
|---|---|---|
| 模型格式/中间表示 | 描述计算图、算子和权重 | ONNX、TFLite、Torch Export、MindIR、Core ML Model |
| 推理 Runtime | 加载模型、优化计算图、调度执行 | LiteRT、ONNX Runtime、ExecuTorch、MNN、ncnn、TNN |
| 计算后端/算子库 | 在 CPU、GPU 或 NPU 上执行算子 | XNNPACK、NEON、Metal、Vulkan、OpenCL |
| OS/芯片 SDK | 使用特定平台的专用加速器 | Core ML、QNN、NeuroPilot、TensorRT、OpenVINO、RKNN |

需要特别注意：

- **ONNX 是模型交换格式，不是推理引擎**；与 MNN、TNN 横向比较的对象应是 ONNX Runtime。
- **XNNPACK、Metal、Vulkan、OpenCL 不是完整模型部署方案**，通常作为 Runtime 的计算后端。
- **Core ML、QNN、TensorRT 等具有明显硬件绑定**，适合用于测量目标平台的性能上限。
- Android NNAPI 已在 Android 15 废弃，不应再作为新项目的独立主方案。

### 1.2 选型优先级

| 目标 | 优先候选 |
|---|---|
| Android 通用方案 | LiteRT、MNN、ONNX Runtime、ncnn、ExecuTorch |
| iOS 通用方案 | Core ML、ONNX Runtime、MNN、ExecuTorch、LiteRT |
| Android+iOS 统一 Runtime | ONNX Runtime、MNN、LiteRT、ExecuTorch |
| 小包体、ARM CPU、Vulkan | ncnn、MNN |
| PyTorch 原生部署 | ExecuTorch |
| ONNX 模型资产复用 | ONNX Runtime、MNN、ncnn |
| Snapdragon NPU | QNN、ONNX Runtime QNN EP、LiteRT QNN Delegate、ExecuTorch QNN Backend |
| Paddle/OCR 生态 | Paddle Lite，同时对比 LiteRT、MNN、ONNX Runtime |
| HarmonyOS/麒麟 | MindSpore Lite、HiAI |
| Intel 边缘设备 | OpenVINO、ONNX Runtime OpenVINO EP |
| NVIDIA Jetson | TensorRT、ONNX Runtime TensorRT EP |

---

## 2. 技术栈总览

```mermaid
flowchart LR
    A["训练框架<br/>PyTorch / TensorFlow<br/>Paddle / MindSpore"]
    B["模型表达<br/>ONNX / TFLite<br/>Torch Export / MindIR"]
    C["通用端侧 Runtime<br/>LiteRT / ONNX Runtime<br/>ExecuTorch / MNN / ncnn"]
    D["计算后端<br/>CPU：NEON / XNNPACK<br/>GPU：Metal / Vulkan / OpenCL<br/>NPU：厂商 Backend / Delegate / EP"]
    E["端智能任务<br/>分类 / 检测 / 分割 / OCR<br/>姿态 / 音频 / 小型 NLP"]
    F["平台与芯片原生 Runtime<br/>Core ML / QNN / NeuroPilot<br/>TensorRT / OpenVINO / RKNN"]

    A --> B --> C --> D --> E
    C -. "硬件深度优化" .-> F
    F --> D
```

Runtime 调用硬件加速通常有三种机制：

| 机制 | 典型框架 | 工作方式 |
|---|---|---|
| Delegate | LiteRT | 将支持的算子或子图委托给 GPU/NPU Delegate |
| Execution Provider，EP | ONNX Runtime | 按硬件能力把计算图切分给 QNN、Core ML、OpenVINO 等 EP |
| Backend/Partitioner | ExecuTorch | 导出阶段将 PyTorch 图降低到 XNNPACK、Core ML、QNN 等后端 |

如果加速后端只支持部分算子，模型会产生子图切分或 CPU 回退。回退虽然能保证模型运行，却可能带来频繁内存复制和调度开销，因此必须纳入性能与可观测性检查。

---

## 3. 通用端侧 Runtime 对比

图例：

- `◎`：该方案的核心平台或主要优势；
- `○`：官方支持；
- `△`：依赖 Delegate、EP、特定版本、算子覆盖或额外适配；
- `—`：不是主要方向。

这些标记表达产品定位和接入路径，不代表未经实测的性能排名。

| 方案 | Android | iOS | Linux/Edge | CPU | GPU | NPU | 模型入口 | 主要优势 | 主要注意点 |
|---|:---:|:---:|:---:|:---:|:---:|:---:|---|---|---|
| [LiteRT](https://ai.google.dev/edge/litert) | ◎ | ○ | ○ | ◎ | ◎ | △ | TFLite；TensorFlow/PyTorch/JAX 转换 | Android 生态、量化、GPU/NPU Delegate 和工具链成熟 | 非 TFLite 模型需要转换；不同 Delegate 的算子覆盖不同 |
| [ONNX Runtime Mobile](https://onnxruntime.ai/docs/get-started/with-mobile.html) | ◎ | ◎ | ◎ | ◎ | ○ | ○ | ONNX、ORT Format | 跨训练框架、跨平台、算子覆盖和 EP 生态强 | 需要裁剪包体；检查子图切分、EP 覆盖和 CPU 回退 |
| [ExecuTorch](https://pytorch.org/projects/executorch/) | ◎ | ◎ | ○ | ◎ | ○ | ○ | PyTorch Export、`.pte` | PyTorch 原生；覆盖 XNNPACK、Vulkan、Core ML、QNN、MediaTek 等后端 | 工具链相对较新；通常需要针对目标后端分别导出 |
| [MNN](https://github.com/alibaba/MNN) | ◎ | ◎ | ○ | ◎ | ◎ | △ | ONNX、TensorFlow、TorchScript、Caffe → MNN | 国内移动端成熟；ARM、Metal、OpenCL、Vulkan 优化较强 | NPU 能力依赖芯片、版本与算子；转换结果需要验精度 |
| [ncnn](https://github.com/Tencent/ncnn) | ◎ | ○ | ◎ | ◎ | ◎ | — | PyTorch/ONNX → pnnx/ncnn | 纯 C++、依赖少、易裁剪；ARM CPU 和 Vulkan 成熟 | 缺少通用 NPU 路线；复杂动态模型支持需提前验证 |
| [TNN](https://github.com/Tencent/TNN) | ○ | ○ | ○ | ○ | ○ | △ | ONNX → TNN | 跨平台、库体积小，在存量移动项目中有实践 | 新项目需重点核查维护活跃度、新算子和新系统适配 |
| [Paddle Lite](https://github.com/PaddlePaddle/Paddle-Lite) | ○ | ○ | ◎ | ◎ | ○ | ○ | Paddle → `.nb` | PaddleOCR、飞桨模型和国产硬件生态 | 非 Paddle 模型的接入路径通常不如 ONNX Runtime 直接 |
| [MindSpore Lite](https://www.mindspore.cn/lite/) | ○ | ○ | ○ | ◎ | ○ | ○ | MindIR、ONNX、TFLite | HarmonyOS、麒麟和华为生态 | 跨厂商场景中的生态优势不如华为目标明显 |
| [Tengine Lite](https://github.com/OAID/Tengine) | ○ | △ | ◎ | ◎ | ○ | △ | ONNX、TensorFlow、Caffe 等 | ARM Linux、嵌入式设备和部分国产芯片适配 | 移动 App 的生态和开发体验不是其最主要优势 |
| [Apache TVM](https://tvm.apache.org/) | △ | △ | ◎ | ○ | ○ | ○ | ONNX、PyTorch 等编译输入 | 可为新硬件生成部署模块，适合编译器和自研芯片场景 | 工程门槛最高，不是开箱即用型移动 Runtime |

### 历史或存量方案

MACE、MegEngine Lite 等仍可能存在于既有项目中。它们适合纳入迁移成本或存量兼容评估，但新项目不应仅根据历史知名度进入首选池；需要先检查最近版本、目标系统支持、算子覆盖、工具链和已知问题。

---

## 4. 平台与芯片原生方案

这组方案代表特定硬件上的原生加速路径或性能上限，不能与跨平台 Runtime 完全等同。

| 方案 | 目标硬件 | 主要加速单元 | 在对比中的角色 | 主要约束 |
|---|---|---|---|---|
| [Core ML](https://developer.apple.com/documentation/CoreML) | iPhone、iPad、Mac | CPU、GPU、Neural Engine | iOS 原生性能、功耗与包体基线 | Apple 平台绑定；需要 Core ML 转换与精度验证 |
| Qualcomm QAIRT/QNN | Snapdragon Android、Windows on Arm、IoT | CPU、GPU、DSP、HTP/NPU | Snapdragon NPU 性能基线 | 芯片与 SDK 绑定；量化、算子和 SoC 兼容要求较强 |
| MediaTek NeuroPilot | MediaTek SoC | APU/NPU | 联发科设备原生性能基线 | SDK 获取、机型和 SoC 版本适配需要提前确认 |
| [OpenVINO](https://docs.openvino.ai/) | Intel PC、工控机、边缘盒子 | CPU、GPU、NPU | Intel 边缘设备主选 | 优势集中在 Intel 硬件生态 |
| [TensorRT](https://docs.nvidia.com/deeplearning/tensorrt/latest/) | NVIDIA Jetson、DRIVE | NVIDIA GPU、DLA | Jetson/DRIVE 性能基线 | NVIDIA 硬件、CUDA、JetPack/TensorRT 版本绑定 |
| RKNN-Toolkit2/Runtime | Rockchip RK35xx、RK3588 等 | Rockchip NPU | 瑞芯微 NPU 主选 | 模型转换、算子和芯片型号绑定 |
| MindSpore Lite/HiAI | Kirin、HarmonyOS | Kirin NPU | 华为消费端原生基线 | 华为平台绑定 |
| CANN/ACL | Ascend、Atlas | Ascend NPU | 昇腾边缘设备主选 | 昇腾软件栈和硬件版本绑定 |
| Horizon OpenExplorer/BPU Runtime | 地平线旭日、征程 | BPU | 智驾、机器人与边缘设备主选 | 地平线芯片绑定 |
| TPU-MLIR/BMRuntime | 算能 Sophgo | TPU | 算能边缘芯片主选 | 算能硬件绑定 |
| NXP eIQ | NXP i.MX | CPU、GPU、NPU | 工业、汽车和嵌入式设备主选 | NXP 硬件和 BSP 绑定 |

> Android NNAPI 已在 Android 15 废弃。Google 建议迁移到 LiteRT GPU 等替代方案，因此本文不将 NNAPI 作为新项目候选。参见 [NNAPI Migration Guide](https://developer.android.com/ndk/guides/neuralnetworks/migration-guide)。

---

## 5. 推荐候选池

| 优先级 | 候选 | 定位 | 是否进入首轮 Benchmark |
|---|---|---|:---:|
| P0 | LiteRT | Android 与 TFLite 生态通用基线 | 是 |
| P0 | ONNX Runtime Mobile | ONNX、跨平台与多硬件 EP 基线 | 是 |
| P0 | MNN | 国内移动端 CPU/GPU 通用基线 | 是 |
| P0 | ncnn | 轻量、ARM CPU 与 Vulkan 基线 | 是 |
| P1 | ExecuTorch | PyTorch 原生端侧战略候选 | 是 |
| P1 | Core ML | iOS 原生硬件性能上限 | iOS 必测 |
| P1 | QNN | Snapdragon NPU 性能上限 | 高通设备必测 |
| P2 | Paddle Lite | PaddleOCR/飞桨资产复用 | 条件纳入 |
| P2 | MindSpore Lite | HarmonyOS/麒麟生态 | 条件纳入 |
| P2 | Tengine Lite | ARM Linux/国产边缘芯片 | 条件纳入 |
| P3 | TNN、MACE、MegEngine Lite | 存量兼容与迁移参考 | 一般不进入新项目首轮 |
| 专项 | TVM | 自研硬件、编译器与深度定制 | 有专项需求时纳入 |

### 建议的首轮组合

```text
通用组：LiteRT + ONNX Runtime Mobile + MNN + ncnn + ExecuTorch
原生组：Core ML（iOS）+ QNN（Snapdragon）
```

这不是最终结论，而是用最少候选覆盖主要路线的 Benchmark 起点。首轮结果出来后，再根据模型来源、目标设备和工程约束淘汰或增加候选。

---

## 6. 按场景快速选型

| 场景 | 首选候选 | 补充候选 | 关键验证项 |
|---|---|---|---|
| Android+iOS 双端统一 | ONNX Runtime、MNN | LiteRT、ExecuTorch | 双端算子一致性、包体、GPU/NPU 覆盖 |
| Android 为主 | LiteRT、MNN、ncnn | ONNX Runtime、ExecuTorch | 机型碎片化、Vulkan/OpenCL、NPU Delegate |
| iOS 为主 | Core ML | ONNX Runtime、MNN、ExecuTorch | Neural Engine 覆盖、首次加载、系统版本 |
| 小型 CV，追求小包体 | ncnn、MNN | 裁剪后的 LiteRT/ONNX Runtime | 动态库大小、算子裁剪、ARM 延迟 |
| OCR、检测、分割 | MNN、ncnn、LiteRT、ONNX Runtime | Paddle 模型增加 Paddle Lite | 前后处理、动态输入、NMS、自定义算子 |
| 音频、小型 Transformer | ONNX Runtime、LiteRT、ExecuTorch | MNN | 动态 Shape、序列长度、内存峰值 |
| Snapdragon NPU | QNN | ORT QNN EP、LiteRT QNN Delegate、ExecuTorch QNN | 量化格式、HTP 覆盖、CPU 回退 |
| Intel 边缘盒子 | OpenVINO | ORT OpenVINO EP | CPU/GPU/NPU 自动选择、并发吞吐 |
| NVIDIA Jetson | TensorRT | ORT TensorRT EP | JetPack/TensorRT 版本、引擎构建时间 |
| Rockchip 设备 | RKNN | ncnn、MNN、ONNX Runtime 作为回退 | NPU 算子覆盖、量化精度、零拷贝 |
| HarmonyOS/麒麟 | MindSpore Lite、HiAI | MNN、LiteRT 视系统支持评估 | 系统 API、麒麟 NPU、应用分发限制 |
| 自研芯片或特殊算子 | TVM、厂商 SDK | ONNX Runtime 自定义 EP | 编译器投入、自定义算子、长期维护成本 |

### 一个实用的决策顺序

```mermaid
flowchart TD
    A["确定目标设备与最低系统版本"] --> B{"是否必须使用专用 NPU？"}
    B -- "是" --> C["先测厂商原生 Runtime<br/>Core ML / QNN / RKNN / OpenVINO / TensorRT"]
    B -- "否" --> D{"模型资产主要来自哪里？"}
    D -- "ONNX" --> E["ONNX Runtime / MNN / ncnn"]
    D -- "PyTorch" --> F["ExecuTorch / ONNX Runtime / LiteRT"]
    D -- "TensorFlow/TFLite" --> G["LiteRT"]
    D -- "Paddle/MindSpore" --> H["对应 Lite Runtime + 通用 Runtime 对照"]
    C --> I["统一模型、精度和设备进行 Benchmark"]
    E --> I
    F --> I
    G --> I
    H --> I
    I --> J["按正确性、性能、资源、功耗和工程成本决策"]
```

---

## 7. Benchmark 指标

### 7.1 统一评测维度

| 维度 | 指标 | 建议口径 |
|---|---|---|
| 正确性 | 转换成功率、输出误差、任务指标变化 | 与训练框架 FP32 输出逐样本对齐；记录最大误差和任务指标差值 |
| 算子覆盖 | 支持算子、子图数量、CPU 回退比例 | 不只记录“能运行”，还要记录多少计算真正进入目标后端 |
| 延迟 | P50、P90、P95、P99 | 区分单线程/多线程、CPU/GPU/NPU、冷态/热态 |
| 吞吐 | FPS、samples/s | 固定并发、Batch、输入尺寸与线程数 |
| 启动 | SDK 初始化、模型加载、首次推理 | 冷启动分别计时；不与预热后的平均延迟混合 |
| 内存 | 常驻内存、推理峰值、临时 Buffer | 使用相同输入和连续运行次数测量 |
| 存储 | 原始模型、部署模型、SDK 包体、App 增量 | 区分压缩包大小和安装后大小 |
| 功耗与温升 | 单次能耗、持续功耗、温度、降频 | 至少连续运行 5～15 分钟观察稳态性能 |
| 精度支持 | FP32、FP16、BF16、INT8、混合精度 | 记录每种精度的模型大小、速度与任务指标 |
| 兼容性 | OS、ABI、SoC、驱动、动态 Shape | 建立覆盖高、中、低端设备的测试矩阵 |
| 稳定性 | 连续运行、并发、多模型、前后台切换 | 记录崩溃、OOM、超时、GPU/NPU 初始化失败 |
| 工程性 | 转换、量化、Profiler、自定义算子、API | 记录从原始模型到端侧首个正确结果的工程时间 |
| 维护性 | Release、社区、许可证、版本兼容 | 评估升级频率、问题响应和长期维护风险 |

### 7.2 Benchmark 公平性约束

1. 使用同一训练权重、同一输入尺寸和同一前后处理。
2. 比较相同数值精度；FP32、FP16、INT8 结果分别成组。
3. 固定线程数、CPU 亲和性、性能模式和设备电量范围。
4. 冷启动与热启动分别测量，明确预热次数。
5. 每组至少运行足够次数，报告分位数而不只报告平均值。
6. 记录完整设备信息：SoC、RAM、OS、驱动、SDK 和 Runtime 版本。
7. 检查 GPU/NPU 是否真正生效，以及是否存在 CPU 回退。
8. 在持续负载下复测，避免只报告尚未温控降频的短时峰值。

### 7.3 结果记录模板

| Runtime | Backend | 精度 | 模型大小 | SDK 增量 | 冷加载 | 首次推理 | P50 | P95 | 峰值内存 | 任务指标 | 回退比例 | 设备/版本 |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| LiteRT | CPU/GPU/NPU | FP32/FP16/INT8 |  |  |  |  |  |  |  |  |  |  |
| ONNX Runtime | CPU/EP | FP32/FP16/INT8 |  |  |  |  |  |  |  |  |  |  |
| ExecuTorch | XNNPACK/Vulkan/厂商 Backend | FP32/FP16/INT8 |  |  |  |  |  |  |  |  |  |  |
| MNN | CPU/Metal/OpenCL/Vulkan | FP32/FP16/INT8 |  |  |  |  |  |  |  |  |  |  |
| ncnn | CPU/Vulkan | FP32/FP16/INT8 |  |  |  |  |  |  |  |  |  |  |
| Core ML/QNN | 原生加速器 | FP32/FP16/INT8 |  |  |  |  |  |  |  |  |  |  |

---

## 8. 官方资料

### 通用 Runtime

- [Google LiteRT](https://ai.google.dev/edge/litert)
- [ONNX Runtime Mobile](https://onnxruntime.ai/docs/get-started/with-mobile.html)
- [ONNX Runtime Execution Providers](https://onnxruntime.ai/docs/execution-providers/)
- [PyTorch ExecuTorch](https://pytorch.org/projects/executorch/)
- [ExecuTorch Backends](https://docs.pytorch.org/executorch/stable/backends-section.html)
- [Alibaba MNN](https://github.com/alibaba/MNN)
- [Tencent ncnn](https://github.com/Tencent/ncnn)
- [Tencent TNN](https://github.com/Tencent/TNN)
- [Paddle Lite](https://github.com/PaddlePaddle/Paddle-Lite)
- [MindSpore Lite](https://www.mindspore.cn/lite/)
- [Tengine](https://github.com/OAID/Tengine)
- [Apache TVM](https://tvm.apache.org/)

### 平台与芯片 Runtime

- [Apple Core ML](https://developer.apple.com/documentation/CoreML)
- [Qualcomm Neural Processing SDK / QNN Documentation](https://docs.qualcomm.com/bundle/publicresource/topics/80-63442-4/developing-apps-qualcomm-neural-processing-sdk.html)
- [Intel OpenVINO](https://docs.openvino.ai/)
- [NVIDIA TensorRT](https://docs.nvidia.com/deeplearning/tensorrt/latest/)
- [Rockchip RKNN Toolkit2](https://github.com/airockchip/rknn-toolkit2)
- [SOPHGO TPU-MLIR](https://github.com/sophgo/tpu-mlir)
- [NXP eIQ Machine Learning Software](https://www.nxp.com/design/design-center/software/eiq-ml-development-environment:EIQ)
- [Android NNAPI Migration Guide](https://developer.android.com/ndk/guides/neuralnetworks/migration-guide)

---

## 结语

端侧小模型没有对所有设备都最优的单一 Runtime。合理的方案是：

1. 用 LiteRT、ONNX Runtime、MNN、ncnn 和 ExecuTorch 覆盖通用路线；
2. 用 Core ML、QNN 或目标芯片 SDK 测量原生硬件上限；
3. 在统一 Benchmark 下比较正确性、延迟、内存、包体、功耗和工程成本；
4. 根据实际设备分布决定采用一个统一 Runtime，还是“统一业务接口 + 多平台 Runtime”的组合架构。

对于多数同时支持 Android 和 iOS 的产品，最终常见落点并不是强行使用一个底层引擎，而是在业务层定义统一推理接口，并允许 iOS 使用 Core ML、Android 使用 LiteRT/QNN，同时保留 ONNX Runtime、MNN 或 ncnn 作为跨平台或 CPU/GPU 回退方案。

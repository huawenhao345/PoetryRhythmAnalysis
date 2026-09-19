# 模型接入与验证记录

这份记录区分“软件能够正确调用模型”和“模型适合现代诗”。2026-09-19 在 Windows 10、Python 3.12.3、16 个逻辑 CPU 的本机完成软件检查；没有现代诗准确率声明。

## g2pW

使用[作者发布的 v2 ONNX 权重](https://github.com/GitYCC/g2pW)及本地 bert-base-chinese 词表。确认字级结果能保留原文坐标，并区分“银行”的 `hang2`、“行走”的 `xing2`、“音乐”的 `yue4` 和“快乐”的 `le4`。

上游 `g2pw==0.1.1` 未完整声明运行依赖，因此本项目显式安装 requests、PyTorch 和兼容的 Transformers 4.x。它虽用 ONNX 推理，仍使用 PyTorch DataLoader。Windows 资源读取需要 UTF-8；模型子进程开启 UTF-8，DataLoader 不再创建额外子进程。

使用 `research/benchmark.py` 禁止网络 socket 连接后实测 35 字符混合样例：冷启动约 **8.51 秒**，三次热运行 **0.30–0.40 秒**，进程 RSS 约 **1125 MiB**。冷启动包含模型校验、加载和首次规则初始化；这是本机样例观察，不是性能保证。[原始记录](benchmarks/g2pw-cpu.json)

## PaddleSpeech ERNIE

来源：[官方 rhy 示例与权重](https://github.com/PaddlePaddle/PaddleSpeech/tree/develop/examples/other/rhy)。下载权重 `ernie-1.0_aishellcsmsc_ckpt_1.3.0.zip`，以 `main_params` 加载完整参数，不重新下载或混用基座权重。

标签契约：0=连续，1=B1，2=B2，3=B3，4=上游句末。4 展示为强边界，但额外保留 `utterance_end=true` 与原始标签；不将诗行换行当作预测停顿。

转换环境独立锁定 Python 3.10、Paddle 2.6.2、PaddleNLP 2.6.1、Paddle2ONNX 1.3.1。旧版 Paddle2ONNX 1.1.0 没有当前 Windows 所需安装包，已换用有 Windows 发行包的 1.3.1。

**已完成 ONNX 转换与验证。** `export_model.py` 检查每个参数名称和形状，比较应用字符词表映射与官方 tokenizer，并对 1、8、8、7、50、98 个有效字符的六组样例比较 Paddle/ONNX logits。六组标签全部一致，最大绝对误差约 **5.01×10⁻⁶**。仅在全部通过后登记 ONNX manifest。[原始转换记录](benchmarks/ernie-onnx-parity.json)

断网模式下，35 字符样例的 ERNIE 冷启动约 **2.38 秒**、热运行 **0.043–0.047 秒**，进程 RSS 约 **570 MiB**。两个模型联合运行的冷启动约 **29.67 秒**，热运行 **0.41–0.68 秒**，RSS 约 **1397 MiB**。首次运行包含 Python/模型加载和校验，桌面其他负载会影响时延。这些是本机单样例测量，不是统计性能基准。[ERNIE 记录](benchmarks/ernie-cpu.json)、[联合运行记录](benchmarks/combined-cpu.json)

服务使用的 ONNX 文件分别约 431.5 MiB（ERNIE）和 605.8 MiB（g2pW）；转换缓存、原始压缩包和隔离环境会额外占用磁盘。正常分析无需 Paddle 工具环境。

如果转换不通过，可显式执行：

```powershell
uv run python research/prepare_models.py ernie --paddle-fallback
```

这会验证原 Paddle 推理后登记隔离进程适配器。需要保留 `research/ernie/.venv` 和桥接脚本；设置页会标明运行时。当前本机已经采用通过验证的 ONNX，因此没有切换到此备用部署方式。转换失败不能被写成 ONNX 已验证，也不能静默改用规则。

## 可复核命令

```powershell
uv sync --extra g2pw --group research
uv run python research/benchmark.py --model g2pw --output docs/benchmarks/g2pw-cpu.json
uv run python research/benchmark.py --model ernie --output docs/benchmarks/ernie-cpu.json
uv run python research/benchmark.py --model both --output docs/benchmarks/combined-cpu.json
```

模型文件不进入 Git。manifest 中包含版本、来源、标签映射和文件 SHA256；研究结果记录清单指纹。离线测试只验证所给样例无联网请求和重复推理一致性；现代诗边界有效性仍需独立人工标注集，使用 `research/evaluate.py` 评测。

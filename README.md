# 诗律 · 中文现代诗韵律研究工作台

在本机浏览器中观察字位对齐的声调示意、节奏骨架、跨行尾韵和结构复现。自动预测、人工读法与原文版本分别保存，可以修改、撤销、比较和导出。**不计算文学质量总分。**

## 启动

需要 Python 3.12.3+、[uv](https://docs.astral.sh/uv/)；从源码首次构建前端需要 Node.js 20.19+ / 22.12+。

```powershell
uv sync
cd web
npm ci
npm run build
cd ..
uv run poetry-rhythm serve
```

打开 **http://127.0.0.1:8765**。服务只监听本机。`uv run python main.py` 也是同一入口。构建后的前端由 Python 提供，日常运行无需 Node 开发服务器。

```powershell
uv run poetry-rhythm serve --port 8765 --data-dir D:/poetry-data
```

默认数据目录是启动目录下的 `.poetry-rhythm/`，也可由 `POETRY_DATA_DIR` 指定，保存 SQLite 和模型。备份时先停止服务，再复制整个目录，不要遗漏 SQLite 的 WAL 文件。

## 使用流程

1. 输入诗歌与标题，或在诗库批量导入 UTF-8 TXT（一文件一首）。空行划分诗节，空格和标点保留。
2. 选择停顿与注音来源后分析。未安装模型时选择规则基线和 pypinyin；模型运行失败明确报错，不悄悄换成规则结果。
3. 点击原文或图中的字，修改字后停顿或读音。B1 为韵律词、B2 为短语、B3 为强边界；“连续”显式移除边界。读音使用数字调号拼音，例如 `hang2`、`lü4` 或 `lv4`。
4. 保存为新读法，自动结果和旧读法保持独立。修改原文后再次分析，创建新的文本版本。
5. 在版本比较中选择同一文本版本的两个结果，查看边界、读音与指标差异。
6. 导出 JSON / JSONL / CSV / SVG / PNG；有修改时先保存读法。导出的 JSON 标注可以导入同一原文的当前分析。

声调图是每字内部的相对调值示意，**不是实测基频**。轻声使用点，未知音使用问号；本调和保守规则变调分开保存，复杂三声串不做强行推断。古诗模式仅提供普通话今音辅助观察。

尾韵跳过标点；末汉字未知时不借用前字。默认按诗节归组，可切到全诗。孤立韵脚为 `x`，不计入重复韵组覆盖率。同字复现与不同字同韵有独立说明。

## 安装预训练模型

首次安装需要联网下载较大的模型；推理仅使用本地文件，不发送诗歌文本，CPU 即可运行。文件登记 SHA256，加载时校验。

```powershell
# 上游 g2pW 的 ONNX API 也需要 PyTorch 数据装载器
uv sync --extra g2pw
uv run python research/prepare_models.py g2pw

# 在 research/ernie 中建立隔离的 Python 3.10 / Paddle 转换环境
uv run python research/prepare_models.py ernie
```

自定义数据目录时追加 `--data-dir D:/poetry-data`。在设置页刷新模型状态，再选择模型。不要在主环境安装旧 Paddle。`uv sync` 会移除未指定的可选依赖；继续使用 g2pW 时应使用 `uv sync --extra g2pw`。

- ERNIE：PaddleSpeech 官方 AISHELL-3/CSMSC 权重，转换后逐样例验证 Paddle 与 ONNX 标签、数值一致性。超过 98 个有效字符使用重叠窗口；上游句末标签单独保存。
- g2pW：官方 v2 ONNX 模型，提供诗节上下文，模型内部使用目标字窗口；缺失读音使用 pypinyin 补充，保留字级来源。Windows 子进程固定 UTF-8。
- 规则：jieba 词性、词边界、标点和短语长度，具有独立版本，可用于离线对照。

实际接入状态见 [模型验证说明](docs/model_validation.md)。朗读语料上的公开结果不代表现代诗准确率。

## 可选在线建议

默认关闭。在设置中填写兼容 Chat Completions 的 API 根地址（通常以 `/v1` 结尾）和模型名称。启动前设置后端环境变量：

```powershell
$env:POETRY_LLM_API_KEY = "你的密钥"
uv run poetry-rhythm serve
```

只有点击在线建议按钮才发送原文。返回边界与引用必须通过位置校验，采纳后另存为读法。密钥不进入浏览器或研究导出，在线失败不改变本地结果。

## 研究数据与评测

JSON/JSONL 包含原文版本、字符 ID、模型输入映射、原始预测、人工覆盖、有效结果、参数与来源。CSV 每行附版本和配置；SVG 的 `<metadata>`、PNG 的 UTF-8 `iTXt` 块包含完整数据包。

诗库支持批量串行分析及本批 JSONL 导出。用独立人工复核的 gold 读法评测：

```powershell
uv run python research/evaluate.py --gold gold.jsonl --predicted predictions.jsonl --split test --output evaluation.json
```

按诗篇 ID 确定 train/dev/test，同诗的不同版本保持同一分区。两份文件必须包含相同文本集合；报告精确 B1/B2/B3、累积 B1+/B2+/B3 的 precision/recall/F1 和边界修改量。应保持诗篇 ID，勿将同诗重新导入成不同 ID 后分入训练与测试。首版没有可据以宣称现代诗准确率的独立标注集。

## 工程结构

| 路径 | 职责 |
|---|---|
| `src/poetry_rhythm_analysis/domain.py` | Pydantic 研究数据契约 |
| `text.py` / `analysis.py` | 原文定位；analyze / derive；可解释特征 |
| `providers.py` / `jobs.py` | 模型适配；单个常驻模型工作进程 |
| `storage.py` / `migrations/` | SQLite / SQLAlchemy / Alembic |
| `api.py` / `online.py` | REST / SSE；在线建议与证据校验 |
| `exports.py` / `cli.py` | 研究导出；本地启动入口 |
| `web/src/` | React / TypeScript / SVG / D3 |
| `research/` | 模型安装、隔离转换、评测工具 |
| `tests/` / `web/e2e/` | 内核、接口和浏览器回归测试 |

旧 Tkinter 草稿保留在 Git 历史，`prompt.txt` 保留原始设想。新架构不依赖 Tkinter 或 Matplotlib。

## 开发与验证

```powershell
uv sync --group dev
uv run pytest -q
uv run ruff check src tests research
cd web
npm ci
npm run test
npm run build
npx playwright install chromium
npm run test:e2e
```

Playwright 使用 8766 端口与独立的 `.poetry-rhythm/e2e` 数据目录。开发时另开终端在 `web/` 运行 `npm run dev`（5173，代理 `/api`）。接口文档：http://127.0.0.1:8765/docs。

已安装两个模型时，可另外验证真实模型与后台进程的完整链路：

```powershell
$env:POETRY_TEST_MODEL_DIR = (Resolve-Path .poetry-rhythm/models).Path
uv run pytest -q tests/test_installed_models.py
```

发布前先在 `web/` 执行 `npm run build`，再回项目根目录执行 `uv build`。生成的 wheel 包含浏览器界面，安装后运行不需要 Node；模型和用户数据独立保存在数据目录，不打入发行包。

## 当前边界

- 布局分行和读法边界独立；每行骨架仍按版式展示，不强制行尾停顿。
- 取消任务后丢弃迟到结果，正在执行的推理完成后再处理下一项。服务重启将未完成任务标为中断，支持显式重跑。
- 文本复现覆盖连续 2–8 字片段、行首/行尾两字和相同节奏序列；文本片段最多展示 30 组。
- 录音、历史韵部、古典格律合规、多用户协作和现代诗微调留作后续扩展。

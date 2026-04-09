# PoetryRhythmAnalysis

一个用于中文诗歌韵律分析的 Python 桌面程序。

## 功能

- 左侧粘贴诗词，右侧展示分析结果。
- 按空行分割诗节，并在结果中用横线区分。
- 对每一行做启发式断句分析，用 `/` 标注停顿位置。
- 将断句结果简化为节奏串，用 `-` 表示字位。
- 基于拼音声调生成韵律变化曲线，并标记诗节起点。
- 提取尾韵并用颜色标出相同韵脚。

## 运行

```bash
uv run python main.py
```

## 项目结构

- `main.py`：程序入口。
- `poetry_rhythm_analysis/app.py`：Tkinter 图形界面。
- `poetry_rhythm_analysis/analysis.py`：诗歌分节、断句、平仄和尾韵分析。
- `poetry_rhythm_analysis/visualization.py`：韵律曲线绘制。
- `poetry_rhythm_analysis/models.py`：数据结构定义。

## 说明

当前版本使用的是规则和词形启发式分析，不是完整的语言学断句模型。它适合做可视化和交互式分析原型，后续如果需要更高准确率，可以替换 `analysis.py` 中的断句和韵脚识别逻辑。

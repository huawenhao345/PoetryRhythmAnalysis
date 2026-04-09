from __future__ import annotations

import matplotlib

matplotlib.use("TkAgg")

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from .models import PoemAnalysis


def configure_matplotlib_fonts() -> None:
    from matplotlib import rcParams

    rcParams["font.sans-serif"] = [
        "Microsoft YaHei",
        "SimHei",
        "Noto Sans CJK SC",
        "DejaVu Sans",
    ]
    rcParams["axes.unicode_minus"] = False


def create_rhythm_figure(analysis: PoemAnalysis) -> Figure:
    configure_matplotlib_fonts()
    figure = Figure(figsize=(9, 5), dpi=100)
    axis = figure.add_subplot(111)

    if not analysis.all_tone_points:
        axis.text(0.5, 0.5, "暂无可绘制内容", ha="center", va="center", fontsize=14)
        axis.set_axis_off()
        return figure

    x_values = [point.global_index + 1 for point in analysis.all_tone_points]
    y_values = [point.cumulative_score for point in analysis.all_tone_points]

    axis.plot(x_values, y_values, color="#34495e", linewidth=2)
    axis.scatter(x_values, y_values, color="#2c3e50", s=12, zorder=3)

    for start_position in analysis.stanza_start_positions:
        axis.axvline(
            start_position, color="#d35400", linestyle="--", linewidth=1.2, alpha=0.7
        )

    axis.set_title("诗歌韵律变化图")
    axis.set_xlabel("字序")
    axis.set_ylabel("韵律趋势")
    axis.grid(True, alpha=0.25)
    axis.margins(x=0.01)
    return figure


def embed_figure(container, figure: Figure) -> FigureCanvasTkAgg:
    canvas = FigureCanvasTkAgg(figure, master=container)
    canvas.draw()
    widget = canvas.get_tk_widget()
    widget.grid(row=0, column=0, sticky="nsew")
    return canvas

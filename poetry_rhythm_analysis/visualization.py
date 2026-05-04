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

    for stanza_idx, (start_x, end_x) in enumerate(analysis.stanza_ranges, start=1):
        if stanza_idx % 2 == 0:
            axis.axvspan(
                start_x - 0.5, end_x + 0.5, color="#ecf0f1", alpha=0.45, zorder=0
            )

    axis.plot(x_values, y_values, color="#34495e", linewidth=2, zorder=2)

    trend_colors = {"上扬": "#e67e22", "平缓": "#7f8c8d", "下降": "#2980b9"}
    for trend_label, color in trend_colors.items():
        trend_points = [
            point
            for point in analysis.all_tone_points
            if point.trend_label == trend_label
        ]
        if not trend_points:
            continue
        trend_x = [point.global_index + 1 for point in trend_points]
        trend_y = [point.cumulative_score for point in trend_points]
        axis.scatter(
            trend_x, trend_y, color=color, s=16, alpha=0.85, zorder=3, label=trend_label
        )

    for stanza_idx, start_position in enumerate(
        analysis.stanza_start_positions, start=1
    ):
        axis.axvline(
            start_position, color="#d35400", linestyle="--", linewidth=1.2, alpha=0.7
        )
        axis.text(
            start_position + 0.1,
            axis.get_ylim()[1],
            f"节{stanza_idx}",
            color="#d35400",
            fontsize=9,
            va="top",
        )

    axis.set_title("诗歌韵律变化图")
    axis.set_xlabel("字序")
    axis.set_ylabel("韵律趋势")
    axis.grid(True, alpha=0.25)
    axis.margins(x=0.01)
    axis.legend(loc="upper left")
    return figure


def embed_figure(container, figure: Figure) -> FigureCanvasTkAgg:
    canvas = FigureCanvasTkAgg(figure, master=container)
    canvas.draw()
    widget = canvas.get_tk_widget()
    widget.grid(row=0, column=0, sticky="nsew")
    return canvas

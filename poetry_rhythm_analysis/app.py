from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

from .analysis import (
    analyze_poem,
    build_rhyme_legend,
    format_analysis_summary,
    format_score_summary,
)
from .models import PoemAnalysis
from .visualization import create_rhythm_figure, embed_figure


class PoetryRhythmApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("中文诗歌韵律分析")
        self.root.geometry("1280x820")
        self.root.minsize(1100, 720)

        self.current_analysis: PoemAnalysis | None = None
        self.chart_canvas: FigureCanvasTkAgg | None = None

        self._build_layout()

    def _build_layout(self) -> None:
        self.root.columnconfigure(0, weight=1)
        self.root.columnconfigure(1, weight=2)
        self.root.rowconfigure(0, weight=1)

        left_frame = ttk.Frame(self.root, padding=12)
        left_frame.grid(row=0, column=0, sticky="nsew")
        left_frame.rowconfigure(1, weight=1)
        left_frame.columnconfigure(0, weight=1)

        input_label = ttk.Label(left_frame, text="输入诗词")
        input_label.grid(row=0, column=0, sticky="w", pady=(0, 8))

        self.input_text = tk.Text(
            left_frame, wrap="word", font=("Microsoft YaHei", 12), undo=True
        )
        self.input_text.grid(row=1, column=0, sticky="nsew")
        self.input_text.insert(
            "1.0",
            "黑夜从大地上升起\n遮住了光明的天空\n丰收后荒凉的大地\n黑夜从你内部升起",
        )

        input_scrollbar = ttk.Scrollbar(
            left_frame, orient="vertical", command=self.input_text.yview
        )
        input_scrollbar.grid(row=1, column=1, sticky="ns")
        self.input_text.configure(yscrollcommand=input_scrollbar.set)

        button_bar = ttk.Frame(left_frame)
        button_bar.grid(row=2, column=0, sticky="ew", pady=(10, 0))

        analyze_button = ttk.Button(
            button_bar, text="开始分析", command=self.analyze_current_text
        )
        analyze_button.grid(row=0, column=0, sticky="w")

        clear_button = ttk.Button(button_bar, text="清空", command=self.clear_text)
        clear_button.grid(row=0, column=1, sticky="w", padx=(8, 0))

        right_frame = ttk.Frame(self.root, padding=12)
        right_frame.grid(row=0, column=1, sticky="nsew")
        right_frame.rowconfigure(0, weight=1)
        right_frame.columnconfigure(0, weight=1)

        self.notebook = ttk.Notebook(right_frame)
        self.notebook.grid(row=0, column=0, sticky="nsew")

        self.summary_tab = ttk.Frame(self.notebook)
        self.chart_tab = ttk.Frame(self.notebook)
        self.rhyme_tab = ttk.Frame(self.notebook)

        self.notebook.add(self.summary_tab, text="文本结果")
        self.notebook.add(self.chart_tab, text="韵律曲线")
        self.notebook.add(self.rhyme_tab, text="尾韵显示")

        self._build_summary_tab()
        self._build_chart_tab()
        self._build_rhyme_tab()

    def _build_summary_tab(self) -> None:
        self.summary_tab.rowconfigure(0, weight=1)
        self.summary_tab.columnconfigure(0, weight=1)

        self.summary_text = tk.Text(
            self.summary_tab,
            wrap="word",
            font=("Microsoft YaHei", 11),
            state="disabled",
        )
        self.summary_text.grid(row=0, column=0, sticky="nsew")
        summary_scrollbar = ttk.Scrollbar(
            self.summary_tab, orient="vertical", command=self.summary_text.yview
        )
        summary_scrollbar.grid(row=0, column=1, sticky="ns")
        self.summary_text.configure(yscrollcommand=summary_scrollbar.set)

    def _build_chart_tab(self) -> None:
        self.chart_tab.rowconfigure(0, weight=1)
        self.chart_tab.columnconfigure(0, weight=1)

        self.chart_placeholder = ttk.Label(
            self.chart_tab, text="点击开始分析后显示韵律变化图"
        )
        self.chart_placeholder.grid(row=0, column=0, sticky="nsew")

    def _build_rhyme_tab(self) -> None:
        self.rhyme_tab.rowconfigure(0, weight=1)
        self.rhyme_tab.columnconfigure(0, weight=1)

        self.rhyme_text = tk.Text(
            self.rhyme_tab, wrap="word", font=("Microsoft YaHei", 11), state="disabled"
        )
        self.rhyme_text.grid(row=0, column=0, sticky="nsew")
        rhyme_scrollbar = ttk.Scrollbar(
            self.rhyme_tab, orient="vertical", command=self.rhyme_text.yview
        )
        rhyme_scrollbar.grid(row=0, column=1, sticky="ns")
        self.rhyme_text.configure(yscrollcommand=rhyme_scrollbar.set)

    def clear_text(self) -> None:
        self.input_text.delete("1.0", tk.END)
        self._set_text_widget(self.summary_text, "")
        self._set_text_widget(self.rhyme_text, "")
        self._clear_chart()

    def analyze_current_text(self) -> None:
        poem_text = self.input_text.get("1.0", tk.END).strip()
        if not poem_text:
            messagebox.showwarning("提示", "请输入一首诗歌后再开始分析。")
            return

        analysis = analyze_poem(poem_text)
        self.current_analysis = analysis

        summary_text = format_analysis_summary(analysis)
        summary_text += "\n" + format_score_summary(analysis)
        self._set_text_widget(self.summary_text, summary_text)

        self._render_rhyme_tab(analysis)

        self._render_chart(analysis)

    def _render_chart(self, analysis: PoemAnalysis) -> None:
        self._clear_chart()
        figure = create_rhythm_figure(analysis)
        self.chart_canvas = embed_figure(self.chart_tab, figure)
        if self.chart_placeholder.winfo_exists():
            self.chart_placeholder.destroy()

    def _clear_chart(self) -> None:
        if self.chart_canvas is not None:
            widget = self.chart_canvas.get_tk_widget()
            if widget.winfo_exists():
                widget.destroy()
            self.chart_canvas = None
        if not self.chart_tab.winfo_children():
            self.chart_placeholder = ttk.Label(
                self.chart_tab, text="点击开始分析后显示韵律变化图"
            )
            self.chart_placeholder.grid(row=0, column=0, sticky="nsew")

    def _render_rhyme_tab(self, analysis: PoemAnalysis) -> None:
        self.rhyme_text.configure(state="normal")
        self.rhyme_text.delete("1.0", tk.END)

        current_line = 1
        rhyme_counter = 1
        for stanza in analysis.stanzas:
            header = f"【诗节 {stanza.index}】\n"
            self.rhyme_text.insert(tk.END, header)
            current_line += 1

            for line in stanza.line_analyses:
                if not line.raw_text:
                    continue
                self.rhyme_text.insert(tk.END, f"{line.raw_text}\n")

                tag_name = line.rhyme_key or f"rhyme_{rhyme_counter}"
                start_column = max(len(line.raw_text) - 1, 0)
                start_index = f"{current_line}.{start_column}"
                end_index = f"{current_line}.{len(line.raw_text)}"
                self.rhyme_text.tag_add(tag_name, start_index, end_index)
                self.rhyme_text.tag_configure(tag_name, foreground=line.rhyme_color)
                current_line += 1
                rhyme_counter += 1

            separator = f"{'─' * 30}\n\n"
            self.rhyme_text.insert(tk.END, separator)
            current_line += 2

        self.rhyme_text.insert(tk.END, build_rhyme_legend(analysis))
        self.rhyme_text.configure(state="disabled")

    def _set_text_widget(self, widget: tk.Text, content: str) -> None:
        widget.configure(state="normal")
        widget.delete("1.0", tk.END)
        widget.insert("1.0", content)
        widget.configure(state="disabled")


def run_app() -> None:
    root = tk.Tk()
    PoetryRhythmApp(root)
    root.mainloop()

# AGENTS.md

## Setup

```bash
uv sync          # install dependencies from uv.lock
```

Python 3.12.3+ required (see `.python-version`). Use `uv` for everything — no `pip`.

## Run

```bash
uv run python main.py
```

This launches a Tkinter desktop GUI. There is no CLI mode.

## Architecture

Single flat package at `poetry_rhythm_analysis/`. Entrypoint `main.py` just calls `poetry_rhythm_analysis.app.run_app()`.

| Module | Role |
|--------|------|
| `models.py` | Dataclasses (`CharacterTone`, `LineAnalysis`, `StanzaAnalysis`, `PoemAnalysis`, `PoemScore`) |
| `analysis.py` | NLP-enhanced line segmentation (jieba), tone scoring, rhyme detection, poem scoring |
| `nlp_utils.py` | jieba word segmentation, POS tagging, word-boundary scoring, LLM segmenter hook |
| `scoring.py` | Multi-dimension poem scoring (rhythm / tone variation / rhyme quality / structure) |
| `visualization.py` | Matplotlib figure + TkAgg canvas |
| `app.py` | Tkinter UI (text input, 3-tab output: summary / chart / rhyme) |

## Gotchas

- `visualization.py:5` calls `matplotlib.use("TkAgg")` at module level. Any import of matplotlib before `visualization` will break the backend selection.
- The app embeds a Matplotlib chart in Tkinter — there are no headless tests and no CLI mode. Testing UI logic requires a display.
- Font fallback order is hardcoded for Chinese glyphs: `Microsoft YaHei` → `SimHei` → `Noto Sans CJK SC`. Linux/macOS may need fonts installed.
- Tone scoring: tone 1=0.0 (level), tone 2=+1.0 (rising), tone 3=-0.6 (falling), tone 4=-1.0 (falling), tone 5/unknown=0.0.
- Line segmentation (`analysis.py`) uses NLP: jieba word boundaries + POS-aware scoring + recursive multi-segment splitting. Falls back to character-level heuristics if jieba features are unavailable.
- Rhyme is detected by taking the last visible character's pinyin final.
- `nlp_utils.build_llm_segmenter()` is a hook for future small-LLM integration (transformers). Currently returns `None`; the default NLP-based segmenter is used instead.
- Poem scoring (`score_poem`) runs automatically during `analyze_poem` and weights: rhythm (25%), tone variation (30%), rhyme quality (25%), structure (20%).

## Testing

No test suite exists. To verify a change, launch the GUI and paste sample text manually.

# Project conventions

## Setup / run

- Python 3.12.3+. Use **uv**, never pip. `uv sync --group dev`; retain `--extra g2pw` when needed.
- Frontend: `cd web`, `npm ci`, `npm run build`. Output: `src/poetry_rhythm_analysis/static/`.
- `uv run poetry-rhythm serve` starts FastAPI on **127.0.0.1:8765**. `main.py` invokes the same CLI. No Tkinter remains.
- Runtime data: `.poetry-rhythm/` or `--data-dir`; never commit databases, model weights, secrets or local exports.
- ERNIE conversion uses a separate **Python 3.10** environment under `research/ernie`; do not install old Paddle dependencies into the application environment.

## Storage preference

- The user prefers **D:** for future downloads and installations; avoid adding large caches to **C:**. Before dependency installation or browser downloads, explicitly set `UV_CACHE_DIR`, `npm_config_cache`, and `PLAYWRIGHT_BROWSERS_PATH` to subdirectories of this project's `.cache/` on D:. Set `HF_HOME` and `TORCH_HOME` there when using tools that download model assets.
- For newly installed Python interpreters, set `UV_PYTHON_INSTALL_DIR` to this project's `.cache/python/`. Existing virtual environments still refer to interpreters on C:; do not remove or move those interpreters without rebuilding and verifying the affected environments.
- Keep model assets under `.poetry-rhythm/models/` and conversion downloads under `.model-build/`, both on D:. C: uv/npm caches are shared with other projects; inventory them separately and do not treat their full size as this project's additions.

## Architecture

- `src/poetry_rhythm_analysis/domain.py`: Pydantic research contracts.
- `text.py`, `analysis.py`: pure text normalization, `analyze` and `derive`.
- `providers.py`: BoundaryPredictor / PronunciationProvider adapters, loaded in the worker only.
- `jobs.py`: one persistent spawn worker and FIFO tasks. Cancelled results never become completed.
- `storage.py`, `migrations/`: SQLAlchemy SQLite and Alembic.
- `api.py`: `/api/v1` REST and SSE. Queue submission must run on the event loop, not in sync endpoint threads.
- `online.py`: opt-in HTTP model, backend-only key, strict source evidence validation.
- `exports.py`: reproducible SVG/CSV; frontend `api.ts` adds PNG iTXt metadata.
- `web/src/`: React TypeScript UI and SVG charts.
- `research/`: explicit downloads, isolated conversion/parity verification, JSONL evaluation.

## Invariants

- Preserve punctuation, whitespace and blank lines; normalize only CRLF/CR to LF.
- Character IDs use Unicode codepoint offsets, never JS UTF-16 indices. UI uses backend IDs; emoji and supplementary Han must stay aligned.
- Visual newlines are not prosodic boundaries. Keep upstream sentence-end labels separately.
- Predictions and annotations are separate. Override 0 explicitly removes a boundary. Never mutate saved results/readings.
- New text means a new revision; old readings stay on their old revision.
- Unknown and neutral tones differ; lexical and surface tones differ. Curves are schematic, not measured pitch.
- No literary quality score. Isolated rhymes do not count as repeated rhyme.
- No silent fallback on model failure. No downloads during inference. Verify manifest hashes on model load.
- Online suggestions require explicit opt-in and adoption; validate IDs and quotes. Do not export keys.
- Add migrations for future schema changes; do not edit already-applied migrations.

## Checks

`uv run pytest -q`; `uv run ruff check src tests research`; then in web: `npm run test`, `npm run build`, `npm run test:e2e`.
Playwright uses port 8766 and `.poetry-rhythm/e2e`; never use the real poem library for test fixtures.
Inspect desktop/mobile screenshots for UI changes. Distinguish software correctness from model accuracy; do not invent modern-poetry accuracy figures.

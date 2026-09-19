import { useEffect, useRef, useState } from "react";
import { api, download, exportPNG } from "./api";
import { Metrics, metricValue, RhythmChart, RhymeChart } from "./Visuals";
import {
  defaults,
  emptyAnnotations,
  type Annotation,
  type Bundle,
  type Comparison,
  type Model,
  type Options,
  type Poem,
  type Reading,
  type Result,
  type Revision,
  type Run,
  type Settings,
  type Suggestion,
} from "./types";

const example =
  "风从远处来\n轻轻推开窗\n我把夜色折起\n放在你的掌上\n\n风又从远处来\n带着微凉的光\n那些未说完的话\n在纸上慢慢生长";
const statusText: Record<string, string> = {
  queued: "等待分析",
  running: "正在分析",
  completed: "分析完成",
  failed: "分析失败",
  cancelled: "已取消",
  interrupted: "服务中断",
};
const stamp = (date: string) =>
  new Date(
    date.endsWith("Z") || date.includes("+") ? date : date + "Z",
  ).toLocaleString("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
export default function App() {
  const [page, setPage] = useState("workbench");
  const [tab, setTab] = useState("rhythm");
  const [title, setTitle] = useState("窗边 · 示例");
  const [author, setAuthor] = useState("");
  const [text, setText] = useState(example);
  const [poemId, setPoemId] = useState<string | null>(null);
  const [revision, setRevision] = useState<Revision | null>(null);
  const [revisions, setRevisions] = useState<Revision[]>([]);
  const [poems, setPoems] = useState<Poem[]>([]);
  const [runId, setRunId] = useState<string | null>(null);
  const [readingId, setReadingId] = useState<string | null>(null);
  const [runs, setRuns] = useState<Run[]>([]);
  const [readings, setReadings] = useState<Reading[]>([]);
  const [result, setResult] = useState<Result | null>(null);
  const [options, setOptions] = useState<Options>(defaults);
  const [annotations, setAnnotations] = useState<Annotation>(emptyAnnotations);
  const [savedSignature, setSavedSignature] = useState("");
  const [history, setHistory] = useState<Annotation[]>([]);
  const [future, setFuture] = useState<Annotation[]>([]);
  const [selected, setSelected] = useState<string[]>([]);
  const [editing, setEditing] = useState(true);
  const [pinyin, setPinyin] = useState("");
  const [readingName, setReadingName] = useState("我的读法");
  const [notes, setNotes] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState("");
  const [job, setJob] = useState<Run | null>(null);
  const [batch, setBatch] = useState<Run[]>([]);
  const [models, setModels] = useState<Model[]>([]);
  const [settings, setSettings] = useState<Settings | null>(null);
  const [suggestion, setSuggestion] = useState<Suggestion | null>(null);
  const [left, setLeft] = useState("");
  const [right, setRight] = useState("");
  const [comparison, setComparison] = useState<Comparison | null>(null);
  const generation = useRef(0);
  const previewSequence = useRef(0);
  const jobGeneration = useRef(0);
  const txtInput = useRef<HTMLInputElement>(null);
  const annInput = useRef<HTMLInputElement>(null);
  const dirtyText =
    !!revision && text.replace(/\r\n?/g, "\n") !== revision.text;
  const signature = JSON.stringify({ annotations, options: result?.options });
  const dirtyReading = !!result && signature !== savedSignature;
  const activeCharacter = result?.document.characters.find(
    (c) => c.id === selected[0],
  );
  const activePron = result?.effective_pronunciations.find(
    (p) => p.character_id === selected[0],
  );
  const activeBoundary = result?.effective_boundaries.find(
    (b) => b.character_id === selected[0],
  );
  const activeJob = job && ["queued", "running"].includes(job.status);

  async function act(label: string, work: () => Promise<void>) {
    setBusy(label);
    setError("");
    setNotice("");
    try {
      await work();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy("");
    }
  }
  async function refreshLibrary() {
    setPoems(await api<Poem[]>("/poems"));
  }
  async function refreshVersions(id: string) {
    const gen = generation.current;
    const [a, b] = await Promise.all([
      api<Run[]>(`/runs?revision_id=${id}`),
      api<Reading[]>(`/readings?revision_id=${id}`),
    ]);
    if (generation.current === gen) {
      setRuns(a);
      setReadings(b);
    }
  }
  useEffect(() => {
    void act("加载", async () => {
      const [p, m, s] = await Promise.all([
        api<Poem[]>("/poems"),
        api<Model[]>("/models"),
        api<Settings>("/settings"),
      ]);
      setPoems(p);
      setModels(m);
      setSettings(s);
      setOptions((o) => ({
        ...o,
        boundary_provider: m.some((x) => x.id === "ernie" && x.available)
          ? "ernie"
          : "rules",
        pronunciation_provider: m.some((x) => x.id === "g2pw" && x.available)
          ? "g2pw"
          : "dictionary",
      }));
    });
  }, []);
  useEffect(() => {
    setPinyin(activePron?.pinyin || "");
  }, [selected[0], activePron?.pinyin]);
  useEffect(() => {
    if (!job || !["queued", "running"].includes(job.status)) return;
    const gen = jobGeneration.current;
    const stream = new EventSource(`/api/v1/runs/${job.id}/events`);
    stream.onmessage = (event) => {
      const update = JSON.parse(event.data) as Run;
      if (generation.current !== gen) {
        stream.close();
        return;
      }
      setJob((old) => (old ? { ...old, ...update } : old));
      setRuns((old) =>
        old.map((r) => (r.id === update.id ? { ...r, ...update } : r)),
      );
      if (!["queued", "running"].includes(update.status)) {
        stream.close();
        if (update.status === "completed")
          void act("载入结果", async () => {
            const finished = await api<Run>(`/runs/${update.id}`);
            if (generation.current !== gen) return;
            if (finished.result) adopt(finished.result, finished.id, null);
            await refreshVersions(update.revision_id);
          });
        else
          setError(
            update.error ||
              `${statusText[update.status]}，可重新分析或主动切换到规则分析。`,
          );
      }
    };
    stream.onerror = () => {
      stream.close();
      if (generation.current === gen)
        setError("进度连接中断。可在诗库重新打开该文本，查看任务状态或重试。");
    };
    return () => stream.close();
  }, [job?.id, job?.status]);
  useEffect(() => {
    if (!batch.some((r) => ["queued", "running"].includes(r.status))) return;
    let disposed = false;
    const interval = setInterval(() => {
      void api<Run[]>("/runs")
        .then((all) => {
          if (!disposed)
            setBatch((old) =>
              old.map((r) => all.find((x) => x.id === r.id) || r),
            );
        })
        .catch(() => {
          if (!disposed) setError("批量任务状态暂时无法读取。");
        });
    }, 1500);
    return () => {
      disposed = true;
      clearInterval(interval);
    };
  }, [batch.some((r) => ["queued", "running"].includes(r.status))]);

  function adopt(
    data: Result,
    id: string,
    reading: string | null,
    name = "我的读法",
    note = "",
  ) {
    previewSequence.current++;
    setResult(data);
    setOptions(data.options);
    setAnnotations(data.annotations);
    setSavedSignature(
      JSON.stringify({ annotations: data.annotations, options: data.options }),
    );
    setRunId(id);
    setReadingId(reading);
    setReadingName(name);
    setNotes(note);
    setHistory([]);
    setFuture([]);
    setEditing(false);
    setSelected([]);
    setSuggestion(null);
    setComparison(null);
  }
  function changeText(value: string) {
    generation.current++;
    previewSequence.current++;
    setText(value);
    setJob(null);
    setSuggestion(null);
  }
  async function startAnalysis() {
    const gen = ++generation.current;
    previewSequence.current++;
    let rev = revision;
    if (!poemId) {
      const data = await api<{ poem: Poem; revision: Revision }>("/poems", {
        title,
        author,
        text,
      });
      if (generation.current !== gen) return;
      setPoemId(data.poem.id);
      rev = data.revision;
    } else if (!rev || dirtyText)
      rev = await api<Revision>(`/poems/${poemId}/revisions`, { text });
    if (!rev || generation.current !== gen) return;
    setRevision(rev);
    setText(rev.text);
    setResult(null);
    setRunId(null);
    setReadingId(null);
    setSelected([]);
    setRevisions(await api<Revision[]>(`/poems/${rev.poem_id}/revisions`));
    const submitted = await api<Run>("/runs", { revision_id: rev.id, options });
    if (generation.current !== gen) return;
    jobGeneration.current = gen;
    setJob(submitted);
    setRuns((old) => [
      submitted,
      ...old.filter((r) => r.revision_id === submitted.revision_id),
    ]);
    setReadings((old) =>
      old.filter((r) => r.revision_id === submitted.revision_id),
    );
    await refreshLibrary();
  }
  async function openRevision(rev: Revision, poem?: Poem) {
    const gen = ++generation.current;
    previewSequence.current++;
    setPage("workbench");
    setRevision(rev);
    setText(rev.text);
    setPoemId(rev.poem_id);
    setResult(null);
    setEditing(true);
    setRunId(null);
    setReadingId(null);
    setSelected([]);
    setSuggestion(null);
    setJob(null);
    setComparison(null);
    if (poem) {
      setTitle(poem.title);
      setAuthor(poem.author);
    }
    const [rs, rd, revs] = await Promise.all([
      api<Run[]>(`/runs?revision_id=${rev.id}`),
      api<Reading[]>(`/readings?revision_id=${rev.id}`),
      api<Revision[]>(`/poems/${rev.poem_id}/revisions`),
    ]);
    if (generation.current !== gen) return;
    setRuns(rs);
    setReadings(rd);
    setRevisions(revs);
    if (rd.length) {
      const r = await api<Reading>(`/readings/${rd[0].id}`);
      if (generation.current === gen)
        adopt(r.result, r.run_id, r.id, r.name, r.notes);
    } else if (rs.find((r) => r.status === "completed")) {
      const r = await api<Run>(
        `/runs/${rs.find((r) => r.status === "completed")!.id}`,
      );
      if (generation.current === gen && r.result) adopt(r.result, r.id, null);
    }
    const pending = rs.find((r) => ["queued", "running"].includes(r.status));
    if (pending && generation.current === gen) {
      jobGeneration.current = gen;
      setJob(pending);
    }
  }
  async function loadVersion(value: string) {
    const gen = ++generation.current;
    const [kind, id] = value.split(":");
    setJob(null);
    if (kind === "reading") {
      const r = await api<Reading>(`/readings/${id}`);
      if (generation.current === gen)
        adopt(r.result, r.run_id, id, r.name, r.notes);
    } else {
      const r = await api<Run>(`/runs/${id}`);
      if (generation.current === gen && r.result) adopt(r.result, id, null);
    }
  }
  async function preview(
    next: Annotation,
    nextOptions = result?.options || options,
    mode: "edit" | "undo" | "redo" | "options" = "edit",
  ) {
    if (!runId) return;
    const seq = ++previewSequence.current;
    const data = await api<Result>("/preview", {
      run_id: runId,
      annotations: next,
      options: nextOptions,
    });
    if (seq !== previewSequence.current) return;
    if (mode === "edit") {
      setHistory((h) => [...h, annotations]);
      setFuture([]);
    }
    if (mode === "undo") {
      setHistory((h) => h.slice(0, -1));
      setFuture((f) => [...f, annotations]);
    }
    if (mode === "redo") {
      setFuture((f) => f.slice(0, -1));
      setHistory((h) => [...h, annotations]);
    }
    setResult(data);
    setAnnotations(next);
    setOptions(nextOptions);
  }
  function setOption<K extends keyof Options>(key: K, value: Options[K]) {
    const next = {
      ...(result &&
      key !== "boundary_provider" &&
      key !== "pronunciation_provider"
        ? result.options
        : options),
      [key]: value,
    };
    if (
      result &&
      key !== "boundary_provider" &&
      key !== "pronunciation_provider"
    )
      void act("更新图形", () => preview(annotations, next, "options"));
    else setOptions(next);
  }
  async function saveReading(
    name = readingName,
    annotation = annotations,
    note = notes,
  ) {
    const gen = generation.current;
    const data = await api<Reading>("/readings", {
      run_id: runId,
      name,
      notes: note,
      annotations: annotation,
      options: result?.options,
    });
    if (generation.current !== gen) return;
    adopt(data.result, data.run_id, data.id, data.name, data.notes);
    await refreshVersions(data.revision_id);
    setNotice("已保存为独立读法，自动预测与旧读法均已保留。");
  }
  async function exportResult(format: string) {
    const kind = readingId ? "reading" : "run";
    const id = readingId || runId;
    if (!id) return;
    const base = `/api/v1/exports/${kind}/${id}`;
    if (format === "png") {
      const [svgResponse, bundle] = await Promise.all([
        fetch(base + "?format=svg"),
        api<Bundle>(`/exports/${kind}/${id}`),
      ]);
      if (!svgResponse.ok) throw new Error("图形导出失败");
      await exportPNG(await svgResponse.text(), bundle, `${title}.png`);
    } else {
      const response = await fetch(`${base}?format=${format}`);
      if (!response.ok) throw new Error("导出失败");
      download(await response.blob(), `${title}.${format}`);
    }
    setNotice("已导出研究材料，文件中包含文本版本和分析配置。");
  }
  async function importTexts(files: FileList | null) {
    if (!files?.length) return;
    const inputs = await Promise.all(
      Array.from(files).map(async (file) => ({
        title: file.name.replace(/\.txt$/i, ""),
        author: "",
        text: await file.text(),
      })),
    );
    await api("/imports/texts", inputs);
    await refreshLibrary();
    setPage("library");
    setNotice(`已导入 ${inputs.length} 首诗歌。`);
  }
  async function importAnnotations(file?: File) {
    if (!file || !result) return;
    const bundle = JSON.parse(await file.text()) as Bundle;
    if (bundle.result?.document.content_hash !== result.document.content_hash)
      throw new Error("标注文件的原文与当前文本版本不一致。");
    await saveReading(
      bundle.reading_name || "导入读法",
      bundle.result.annotations,
      bundle.notes || "从研究数据导入",
    );
  }
  const choices = [
    ...runs
      .filter((r) => r.status === "completed")
      .map((r) => ({
        value: "run:" + r.id,
        label: `自动 · ${r.options.boundary_provider === "rules" ? "规则" : "ERNIE"} · ${stamp(r.created_at)}`,
      })),
    ...readings.map((r) => ({
      value: "reading:" + r.id,
      label: r.name + " · " + stamp(r.created_at),
    })),
  ];
  function newPoem() {
    generation.current++;
    previewSequence.current++;
    setPage("workbench");
    setTitle("未命名诗歌");
    setAuthor("");
    setText("");
    setPoemId(null);
    setRevision(null);
    setRevisions([]);
    setResult(null);
    setRunId(null);
    setReadingId(null);
    setRuns([]);
    setReadings([]);
    setSelected([]);
    setJob(null);
    setSuggestion(null);
    setEditing(true);
    setError("");
    setNotice("");
    setOptions({
      ...defaults,
      boundary_provider: models.some((m) => m.id === "ernie" && m.available)
        ? "ernie"
        : "rules",
      pronunciation_provider: models.some((m) => m.id === "g2pw" && m.available)
        ? "g2pw"
        : "dictionary",
    });
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <button
          className="brand"
          onClick={() => setPage("workbench")}
          aria-label="诗律工作台"
        >
          <span className="brand-mark">律</span>
          <span>
            诗律<small>POETRY RHYTHM LAB</small>
          </span>
        </button>
        <nav aria-label="主导航">
          {[
            ["workbench", "分析工作台"],
            ["library", "诗库"],
            ["compare", "版本比较"],
            ["settings", "设置"],
          ].map(([key, label]) => (
            <button
              key={key}
              className={page === key ? "active" : ""}
              onClick={() => {
                setPage(key);
                if (key === "library") void act("加载诗库", refreshLibrary);
              }}
            >
              {label}
            </button>
          ))}
        </nav>
        <span className="local-badge">
          <i /> 本地工作台
        </span>
      </header>
      <main>
        {error && (
          <div className="message error" role="alert">
            <span>{error}</span>
            <button onClick={() => setError("")} aria-label="关闭错误">
              ×
            </button>
          </div>
        )}
        {notice && (
          <div className="message notice" role="status">
            <span>{notice}</span>
            <button onClick={() => setNotice("")} aria-label="关闭提示">
              ×
            </button>
          </div>
        )}
        {page === "workbench" && (
          <>
            <div className="page-heading">
              <div>
                <div className="eyebrow">READ THE RHYTHM</div>
                <h1>让诗的声音，变得可见。</h1>
                <p>从字音、停顿与复现出发，观察一种读法，也保留另一种可能。</p>
              </div>
              <button className="button subtle" onClick={newPoem}>
                ＋ 新建诗歌
              </button>
            </div>
            <div className="workspace">
              <section className="panel source-panel">
                <div className="panel-heading">
                  <h2>
                    <span className="step">01</span> 诗歌文本
                  </h2>
                  <div className="segmented-control">
                    <button
                      className={editing ? "active" : ""}
                      onClick={() => setEditing(true)}
                    >
                      编辑
                    </button>
                    <button
                      className={!editing ? "active" : ""}
                      disabled={!result || dirtyText}
                      onClick={() => setEditing(false)}
                    >
                      标注
                    </button>
                  </div>
                </div>
                <div className="poem-meta">
                  <input
                    aria-label="诗歌标题"
                    value={title}
                    disabled={!!poemId}
                    onChange={(e) => setTitle(e.target.value)}
                    placeholder="诗歌标题"
                  />
                  <input
                    aria-label="作者"
                    value={author}
                    disabled={!!poemId}
                    onChange={(e) => setAuthor(e.target.value)}
                    placeholder="作者 / 可留空"
                  />
                </div>
                {revisions.length > 1 && (
                  <label className="revision-select">
                    文本版本
                    <select
                      aria-label="文本版本"
                      value={revision?.id}
                      onChange={(e) =>
                        void act("打开文本版本", () =>
                          openRevision(
                            revisions.find((r) => r.id === e.target.value)!,
                          ),
                        )
                      }
                    >
                      {revisions.map((r, i) => (
                        <option key={r.id} value={r.id}>
                          v{revisions.length - i} · {stamp(r.created_at)}
                        </option>
                      ))}
                    </select>
                  </label>
                )}
                {editing ? (
                  <textarea
                    aria-label="诗歌原文"
                    className="poem-editor"
                    value={text}
                    onChange={(e) => changeText(e.target.value)}
                    spellCheck={false}
                    placeholder={"在这里写下或粘贴一首诗\n\n用空行划分诗节"}
                  />
                ) : (
                  result && (
                    <div
                      className="annotated-poem"
                      aria-label="可交互的诗歌原文"
                    >
                      {result.document.text.split("\n").map((line, i) => {
                        const docLine = result.document.lines.find(
                          (l) => l.id === `l${i}`,
                        );
                        return (
                          <div
                            key={i}
                            className={
                              line.trim() ? "annotated-line" : "blank-line"
                            }
                          >
                            {docLine
                              ? docLine.character_ids.map((id) => {
                                  const c = result.document.characters.find(
                                    (x) => x.id === id,
                                  )!;
                                  const b = result.effective_boundaries.find(
                                    (x) => x.character_id === id,
                                  );
                                  const rhyme = result.lines.find(
                                    (l) => l.tail_id === id,
                                  );
                                  const manual =
                                    id in annotations.boundaries ||
                                    id in annotations.pronunciations;
                                  return (
                                    <span key={id}>
                                      {c.han_index ? (
                                        <button
                                          data-character-id={id}
                                          className={`character ${selected.includes(id) ? "selected" : ""} ${manual ? "manual" : ""}`}
                                          style={{ color: rhyme?.rhyme_color }}
                                          aria-label={`标注${c.text}，字位${c.han_index}`}
                                          onClick={() => setSelected([id])}
                                        >
                                          {c.text}
                                        </button>
                                      ) : (
                                        c.text
                                      )}
                                      {b &&
                                        b.level >=
                                          result.options.boundary_level && (
                                          <button
                                            className="boundary-marker"
                                            aria-label={`修改${c.text}后的停顿`}
                                            onClick={() => setSelected([id])}
                                          >
                                            {b.level === 3 ? "//" : "/"}
                                          </button>
                                        )}
                                    </span>
                                  );
                                })
                              : line || "\u00a0"}
                          </div>
                        );
                      })}
                    </div>
                  )
                )}
                <div className="source-footer">
                  <span>
                    {result && !dirtyText
                      ? `${result.document.stanza_ids.length} 诗节 · ${result.lines.length} 行 · ${result.document.characters.filter((c) => c.han_index).length} 字`
                      : "保留原文、空行和标点"}
                  </span>
                  <button
                    onClick={() => txtInput.current?.click()}
                    className="text-button"
                  >
                    导入 TXT ↗
                  </button>
                </div>
                {dirtyText && (
                  <p className="inline-note">
                    原文已修改。再次分析将保存新的文本版本，旧读法保留在原版本。
                  </p>
                )}
                <div className="analysis-controls">
                  <label>
                    停顿分析
                    <select
                      aria-label="停顿分析"
                      value={options.boundary_provider}
                      onChange={(e) =>
                        setOption(
                          "boundary_provider",
                          e.target.value as Options["boundary_provider"],
                        )
                      }
                    >
                      <option value="rules">规则基线 · 离线</option>
                      <option
                        value="ernie"
                        disabled={
                          !models.find((m) => m.id === "ernie")?.available
                        }
                      >
                        ERNIE 预训练模型
                        {!models.find((m) => m.id === "ernie")?.available
                          ? " · 未安装"
                          : ""}
                      </option>
                    </select>
                  </label>
                  <label>
                    注音方式
                    <select
                      aria-label="注音方式"
                      value={options.pronunciation_provider}
                      onChange={(e) =>
                        setOption(
                          "pronunciation_provider",
                          e.target.value as Options["pronunciation_provider"],
                        )
                      }
                    >
                      <option value="dictionary">pypinyin 词典</option>
                      <option
                        value="g2pw"
                        disabled={
                          !models.find((m) => m.id === "g2pw")?.available
                        }
                      >
                        g2pW 语境注音
                        {!models.find((m) => m.id === "g2pw")?.available
                          ? " · 未安装"
                          : ""}
                      </option>
                    </select>
                  </label>
                  <label>
                    文本类型
                    <select
                      aria-label="文本类型"
                      value={options.reading_mode}
                      onChange={(e) =>
                        setOption(
                          "reading_mode",
                          e.target.value as Options["reading_mode"],
                        )
                      }
                    >
                      <option value="modern">现代诗</option>
                      <option value="classical">古诗 · 普通话辅助</option>
                    </select>
                  </label>
                </div>
                <button
                  className="button primary analyze-button"
                  disabled={!!busy || !!activeJob || !text.trim()}
                  onClick={() => void act("提交分析", startAnalysis)}
                >
                  {activeJob
                    ? statusText[job!.status] + "…"
                    : result
                      ? "重新分析 →"
                      : "开始分析 →"}
                </button>
                {activeJob && (
                  <button
                    className="text-button cancel"
                    onClick={() =>
                      void act("取消任务", async () => {
                        const updated = await api<Run>(
                          `/runs/${job!.id}/cancel`,
                          {},
                        );
                        setJob(updated);
                      })
                    }
                  >
                    取消任务
                  </button>
                )}
                {runs.length > 0 && (
                  <details className="run-history">
                    <summary>分析记录 · {runs.length} 次</summary>
                    {runs.map((r) => (
                      <div key={r.id}>
                        <span>
                          {stamp(r.created_at)} · {r.options.boundary_provider}{" "}
                          / {r.options.pronunciation_provider}
                        </span>
                        <strong>{statusText[r.status]}</strong>
                        {r.error && <p>{r.error}</p>}
                      </div>
                    ))}
                    <p>失败或中断的任务可以选择配置后重新分析。</p>
                  </details>
                )}
                {activeCharacter && !editing && !dirtyText && (
                  <div className="annotation-card">
                    <div className="annotation-title">
                      <strong>{activeCharacter.text}</strong>
                      <span>
                        第 {activeCharacter.han_index} 字 ·{" "}
                        {activePron?.pinyin || "读音未知"}
                        <small>
                          来源：{activePron?.source} / 停顿：
                          {activeBoundary?.source || "无边界"}
                        </small>
                      </span>
                      <button
                        className="text-button"
                        onClick={() => setSelected([])}
                        aria-label="关闭标注"
                      >
                        ×
                      </button>
                    </div>
                    <label>字后停顿</label>
                    <div className="boundary-options">
                      {["连续", "B1", "B2 /", "B3 //"].map((label, level) => (
                        <button
                          key={level}
                          aria-label={`设为${label}`}
                          className={
                            (activeBoundary?.level || 0) === level
                              ? "active"
                              : ""
                          }
                          disabled={!!busy}
                          onClick={() =>
                            void act("修改停顿", () =>
                              preview({
                                ...annotations,
                                boundaries: {
                                  ...annotations.boundaries,
                                  [activeCharacter.id]: level,
                                },
                              }),
                            )
                          }
                        >
                          {label}
                        </button>
                      ))}
                    </div>
                    <div className="pronunciation-input">
                      <input
                        aria-label="修正拼音"
                        placeholder="带调拼音，例如 xing2"
                        value={pinyin}
                        onChange={(e) => setPinyin(e.target.value)}
                      />
                      <button
                        className="button small"
                        disabled={!!busy || !pinyin.trim()}
                        onClick={() =>
                          void act("修改读音", () =>
                            preview({
                              ...annotations,
                              pronunciations: {
                                ...annotations.pronunciations,
                                [activeCharacter.id]: pinyin,
                              },
                            }),
                          )
                        }
                      >
                        应用读音
                      </button>
                    </div>
                    <button
                      className="text-button"
                      disabled={!!busy}
                      onClick={() =>
                        void act("恢复预测", async () => {
                          const next = structuredClone(annotations);
                          delete next.boundaries[activeCharacter.id];
                          delete next.pronunciations[activeCharacter.id];
                          await preview(next);
                        })
                      }
                    >
                      此字恢复自动预测
                    </button>
                    {activePron?.sandhi_rule && (
                      <p className="muted">
                        变调规则：{activePron.sandhi_rule}
                      </p>
                    )}
                  </div>
                )}
              </section>
              <section className="panel results-panel">
                <div className="panel-heading">
                  <h2>
                    <span className="step">02</span> 韵律观察
                  </h2>
                  <span className="micro-label">
                    {result
                      ? `${result.provenance.boundary_provider === "rules" ? "规则分析" : "模型分析"} / ${readingId ? "已保存读法" : "自动结果"}${dirtyReading ? " · 有未保存修改" : ""}`
                      : "等待分析"}
                  </span>
                </div>
                {result && !dirtyText ? (
                  <>
                    <div className="result-toolbar">
                      <select
                        aria-label="读法版本"
                        value={
                          readingId ? "reading:" + readingId : "run:" + runId
                        }
                        disabled={!!busy}
                        onChange={(e) =>
                          void act("打开读法", () =>
                            loadVersion(e.target.value),
                          )
                        }
                      >
                        {choices.map((c) => (
                          <option key={c.value} value={c.value}>
                            {c.label}
                          </option>
                        ))}
                      </select>
                      <div className="undo-controls">
                        <button
                          disabled={!history.length || !!busy}
                          onClick={() =>
                            void act("撤销", () =>
                              preview(history.at(-1)!, options, "undo"),
                            )
                          }
                        >
                          ↶ 撤销
                        </button>
                        <button
                          disabled={!future.length || !!busy}
                          onClick={() =>
                            void act("重做", () =>
                              preview(future.at(-1)!, options, "redo"),
                            )
                          }
                        >
                          ↷ 重做
                        </button>
                      </div>
                    </div>
                    <div className="tabs" role="tablist">
                      {[
                        ["rhythm", "声调与节奏"],
                        ["rhyme", "尾韵关系"],
                        ["metrics", "复现与指标"],
                      ].map(([key, label]) => (
                        <button
                          role="tab"
                          aria-selected={tab === key}
                          key={key}
                          className={tab === key ? "active" : ""}
                          onClick={() => setTab(key)}
                        >
                          {label}
                        </button>
                      ))}
                    </div>
                    <div className="chart-options">
                      <label>
                        边界
                        <select
                          aria-label="显示边界等级"
                          value={result.options.boundary_level}
                          onChange={(e) =>
                            setOption(
                              "boundary_level",
                              Number(e.target.value) as 1 | 2 | 3,
                            )
                          }
                        >
                          <option value="1">B1+ · 详细</option>
                          <option value="2">B2+ · 短语</option>
                          <option value="3">B3 · 强边界</option>
                        </select>
                      </label>
                      <label>
                        声调
                        <select
                          aria-label="声调模式"
                          value={result.options.tone_mode}
                          onChange={(e) =>
                            setOption(
                              "tone_mode",
                              e.target.value as Options["tone_mode"],
                            )
                          }
                        >
                          <option value="lexical">本调</option>
                          <option value="sandhi">规则变调</option>
                        </select>
                      </label>
                      <label>
                        韵部
                        <select
                          aria-label="韵部体系"
                          value={result.options.rhyme_system}
                          onChange={(e) =>
                            setOption(
                              "rhyme_system",
                              e.target.value as Options["rhyme_system"],
                            )
                          }
                        >
                          <option value="tongyun">中华通韵</option>
                          <option value="strict">严格韵母</option>
                        </select>
                      </label>
                      <label>
                        范围
                        <select
                          aria-label="押韵范围"
                          value={result.options.rhyme_scope}
                          onChange={(e) =>
                            setOption(
                              "rhyme_scope",
                              e.target.value as Options["rhyme_scope"],
                            )
                          }
                        >
                          <option value="stanza">诗节</option>
                          <option value="poem">全诗</option>
                        </select>
                      </label>
                    </div>
                    <div className="result-content">
                      {tab === "rhythm" ? (
                        <>
                          <div className="chart-intro">
                            <h3>每一个字，都有自己的起伏。</h3>
                            <span>声调示意 · 点击字形或曲线修正</span>
                          </div>
                          <RhythmChart
                            result={result}
                            selected={selected}
                            onSelect={(ids) => {
                              setSelected(ids);
                              setEditing(false);
                            }}
                          />
                        </>
                      ) : tab === "rhyme" ? (
                        <>
                          <div className="chart-intro">
                            <h3>在行与行之间，听见回响。</h3>
                            <span>同色同韵 · x 表示孤立韵脚</span>
                          </div>
                          <RhymeChart
                            result={result}
                            onSelect={(ids) => {
                              setSelected(ids);
                              setEditing(false);
                            }}
                          />
                        </>
                      ) : (
                        <Metrics
                          result={result}
                          onSelect={(ids) => {
                            setSelected(ids);
                            setEditing(false);
                          }}
                        />
                      )}
                    </div>
                    <div className="chart-footnote">
                      {result.predictions.warnings.join(" ")}
                      <span>
                        轻声以圆点表示；曲线高低为相对调值，横轴为汉字字位。
                      </span>
                    </div>
                    <div className="save-area">
                      <div className="reading-fields">
                        <label>
                          读法名称
                          <input
                            aria-label="读法名称"
                            value={readingName}
                            onChange={(e) => setReadingName(e.target.value)}
                          />
                        </label>
                        <label>
                          研究备注
                          <textarea
                            aria-label="研究备注"
                            rows={2}
                            value={notes}
                            onChange={(e) => setNotes(e.target.value)}
                            placeholder="记录这次停顿或读音选择的理由…"
                          />
                        </label>
                      </div>
                      <div className="save-actions">
                        <button
                          className="button primary"
                          disabled={!!busy}
                          onClick={() =>
                            void act("保存读法", () => saveReading())
                          }
                        >
                          保存为新读法
                        </button>
                        <button
                          className="button subtle"
                          disabled={!!busy}
                          onClick={() => annInput.current?.click()}
                        >
                          导入标注
                        </button>
                        <select
                          aria-label="导出研究材料"
                          value=""
                          disabled={dirtyReading || !!busy}
                          onChange={(e) => {
                            if (e.target.value)
                              void act("导出", () =>
                                exportResult(e.target.value),
                              );
                          }}
                        >
                          <option value="">导出研究材料 ↗</option>
                          {["JSON", "JSONL", "CSV", "SVG", "PNG"].map((f) => (
                            <option key={f} value={f.toLowerCase()}>
                              {f}
                            </option>
                          ))}
                        </select>
                      </div>
                      {dirtyReading && (
                        <p className="inline-note">
                          先保存当前读法，即可导出这次修改。
                        </p>
                      )}
                    </div>
                    {settings?.online_enabled && (
                      <div className="online-area">
                        <button
                          className="button subtle"
                          disabled={!!busy}
                          onClick={() =>
                            void act("获取在线建议", async () => {
                              const gen = generation.current;
                              const data = await api<Suggestion>(
                                `/runs/${runId}/suggest`,
                                {},
                              );
                              if (generation.current === gen)
                                setSuggestion(data);
                            })
                          }
                        >
                          在线模型：建议另一种读法
                        </button>
                        <p className="muted">
                          点击后将当前原文发送到设置中的服务。
                        </p>
                        {suggestion && (
                          <div>
                            <p className="online-commentary">
                              {suggestion.suggestion.commentary}
                            </p>
                            {suggestion.suggestion.evidence.map((e, i) => (
                              <button
                                className="quote-button"
                                key={i}
                                onClick={() => {
                                  setSelected(e.character_ids);
                                  setEditing(false);
                                }}
                              >
                                “{e.quote}” ↗
                              </button>
                            ))}
                            <p>
                              {
                                Object.keys(suggestion.suggestion.boundaries)
                                  .length
                              }{" "}
                              处候选边界 · {suggestion.provider}
                            </p>
                            <button
                              className="button"
                              disabled={!!busy}
                              onClick={() =>
                                void act("保存候选读法", () =>
                                  saveReading(
                                    "在线候选 · " + suggestion.provider,
                                    {
                                      ...annotations,
                                      boundaries: {
                                        ...annotations.boundaries,
                                        ...suggestion.suggestion.boundaries,
                                      },
                                    },
                                    `在线建议来源：${suggestion.provider}\n${suggestion.suggestion.commentary}\n${JSON.stringify(suggestion.suggestion.evidence)}`,
                                  ),
                                )
                              }
                            >
                              采纳并保存为新读法
                            </button>
                          </div>
                        )}
                      </div>
                    )}
                  </>
                ) : (
                  <div className="empty-state">
                    <div className="empty-wave">— ˊ ˇ ˋ</div>
                    <h3>
                      {dirtyText
                        ? "新的诗句，等待新的读法。"
                        : activeJob
                          ? "正在寻找诗句里的节奏…"
                          : "从一首诗开始"}
                    </h3>
                    <p>
                      {dirtyText
                        ? "点击重新分析，为新文本建立独立的研究记录。"
                        : "左侧输入诗歌，开始观察停顿、声调与行间的回响。"}
                    </p>
                    <div className="empty-features">
                      <span>字位对齐</span>
                      <span>人工修正</span>
                      <span>读法比较</span>
                      <span>研究导出</span>
                    </div>
                  </div>
                )}
              </section>
            </div>
          </>
        )}
        {page === "library" && (
          <>
            <div className="page-heading">
              <div>
                <div className="eyebrow">YOUR COLLECTION</div>
                <h1>诗库</h1>
                <p>每一首诗的原文、读法与分析记录，都保存在本机。</p>
              </div>
              <div className="actions">
                <button
                  className="button subtle"
                  onClick={() => txtInput.current?.click()}
                >
                  导入 TXT 文件
                </button>
                <button className="button primary" onClick={newPoem}>
                  ＋ 新建诗歌
                </button>
              </div>
            </div>
            <div className="library-toolbar">
              <span>{poems.length} 首诗歌</span>
              <button
                className="text-button"
                disabled={!poems.length || !!busy}
                onClick={() =>
                  void act("批量分析", async () => {
                    setBatch(
                      await api<Run[]>(
                        "/batches",
                        poems.map((p) => ({
                          revision_id: p.latest_revision.id,
                          options,
                        })),
                      ),
                    );
                    setNotice("批量任务已提交，按顺序使用同一个工作进程分析。");
                  })
                }
              >
                按当前配置批量分析 →
              </button>
              <button
                className="text-button"
                disabled={
                  !batch.some((r) => r.status === "completed") || !!busy
                }
                onClick={() =>
                  void act("导出批量数据", async () => {
                    const data = await Promise.all(
                      batch
                        .filter((r) => r.status === "completed")
                        .map((r) => api<Bundle>(`/exports/run/${r.id}`)),
                    );
                    download(
                      new Blob(
                        [data.map((d) => JSON.stringify(d)).join("\n") + "\n"],
                        { type: "application/x-ndjson" },
                      ),
                      "poetry-batch.jsonl",
                    );
                  })
                }
              >
                导出本批 JSONL
              </button>
            </div>
            {batch.length > 0 && (
              <div className="batch-status">
                {batch.map((r, i) => (
                  <span
                    key={r.id}
                    className={r.status === "failed" ? "failed" : ""}
                  >
                    {i + 1}. {statusText[r.status]}
                    {r.error && <small>{r.error}</small>}
                    {["queued", "running"].includes(r.status) && (
                      <button
                        className="text-button"
                        onClick={() =>
                          void act("取消", async () => {
                            const data = await api<Run>(
                              `/runs/${r.id}/cancel`,
                              {},
                            );
                            setBatch((old) =>
                              old.map((x) => (x.id === data.id ? data : x)),
                            );
                          })
                        }
                      >
                        取消
                      </button>
                    )}
                  </span>
                ))}
              </div>
            )}
            <div className="library-grid">
              {poems.map((poem, i) => (
                <button
                  className="poem-card"
                  key={poem.id}
                  onClick={() =>
                    void act("打开诗歌", () =>
                      openRevision(poem.latest_revision, poem),
                    )
                  }
                >
                  <span className="collection-number">
                    {String(i + 1).padStart(2, "0")}
                  </span>
                  <h2>{poem.title}</h2>
                  <p className="poem-author">{poem.author || "作者未记"}</p>
                  <pre>
                    {poem.latest_revision.text
                      .split("\n")
                      .slice(0, 4)
                      .join("\n")}
                  </pre>
                  <div>
                    {poem.revision_count} 个文本版本 <span>打开研究记录 ↗</span>
                  </div>
                </button>
              ))}
              {!poems.length && (
                <div className="empty-library">
                  诗库还是空的。导入文本或新建诗歌，开始第一份记录。
                </div>
              )}
            </div>
          </>
        )}
        {page === "compare" && (
          <>
            <div className="page-heading">
              <div>
                <div className="eyebrow">MULTIPLE READINGS</div>
                <h1>比较两种读法</h1>
                <p>在同一文本版本上，观察停顿、读音和指标如何变化。</p>
              </div>
            </div>
            <section className="panel compare-panel">
              <div className="compare-controls">
                <label>
                  读法 A
                  <select
                    aria-label="读法 A"
                    value={left}
                    onChange={(e) => setLeft(e.target.value)}
                  >
                    <option value="">选择读法</option>
                    {choices.map((c) => (
                      <option key={c.value} value={c.value}>
                        {c.label}
                      </option>
                    ))}
                  </select>
                </label>
                <span>⇄</span>
                <label>
                  读法 B
                  <select
                    aria-label="读法 B"
                    value={right}
                    onChange={(e) => setRight(e.target.value)}
                  >
                    <option value="">选择读法</option>
                    {choices.map((c) => (
                      <option key={c.value} value={c.value}>
                        {c.label}
                      </option>
                    ))}
                  </select>
                </label>
                <button
                  className="button primary"
                  disabled={!left || !right || !!busy}
                  onClick={() =>
                    void act("比较", async () => {
                      const [lk, li] = left.split(":");
                      const [rk, ri] = right.split(":");
                      setComparison(
                        await api<Comparison>(
                          `/compare?left_kind=${lk}&left_id=${li}&right_kind=${rk}&right_id=${ri}`,
                        ),
                      );
                    })
                  }
                >
                  比较差异
                </button>
              </div>
              {comparison ? (
                <>
                  <div className="comparison-summary">
                    <strong>{comparison.boundary_changes.length}</strong>{" "}
                    处停顿变化{" "}
                    <strong>{comparison.pronunciation_changes.length}</strong>{" "}
                    处读音变化
                  </div>
                  <div className="comparison-readings">
                    {[comparison.left, comparison.right].map((b, i) => (
                      <div key={i}>
                        <h3>
                          {i ? "B" : "A"} · {b.reading_name || "自动分析"}
                        </h3>
                        {b.result.document.lines.map((l) => (
                          <p key={l.id}>
                            {l.character_ids.map((id) => {
                              const c = b.result.document.characters.find(
                                (x) => x.id === id,
                              )!;
                              const boundary =
                                b.result.effective_boundaries.find(
                                  (x) => x.character_id === id,
                                );
                              const change =
                                comparison.boundary_changes.some(
                                  (x) => x.character_id === id,
                                ) ||
                                comparison.pronunciation_changes.some(
                                  (x) => x.character_id === id,
                                );
                              const p = b.result.effective_pronunciations.find(
                                (x) => x.character_id === id,
                              );
                              return (
                                <span
                                  key={id}
                                  className={change ? "changed" : ""}
                                  title={`${id} · ${p?.pinyin || ""}`}
                                >
                                  {c.text}
                                  {boundary &&
                                  boundary.level >=
                                    b.result.options.boundary_level
                                    ? boundary.level === 3
                                      ? "//"
                                      : "/"
                                    : ""}
                                </span>
                              );
                            })}
                          </p>
                        ))}
                      </div>
                    ))}
                  </div>
                  {comparison.pronunciation_changes.length > 0 && (
                    <div className="pronunciation-diffs">
                      {comparison.pronunciation_changes.map((c) => (
                        <p key={c.character_id}>
                          {
                            comparison.left.result.document.characters.find(
                              (x) => x.id === c.character_id,
                            )?.text
                          }
                          （{c.character_id}）：{c.before || "未知"} →{" "}
                          {c.after || "未知"}
                        </p>
                      ))}
                    </div>
                  )}
                  <table>
                    <thead>
                      <tr>
                        <th>指标</th>
                        <th>读法 A</th>
                        <th>读法 B</th>
                      </tr>
                    </thead>
                    <tbody>
                      {comparison.left.result.metrics.map((m) => (
                        <tr key={m.key}>
                          <td>{m.label}</td>
                          <td>{metricValue(m.value, m.unit)}</td>
                          <td>
                            {metricValue(
                              comparison.right.result.metrics.find(
                                (x) => x.key === m.key,
                              )!.value,
                              m.unit,
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </>
              ) : (
                <div className="empty-state">
                  <h3>
                    {choices.length < 2
                      ? "先为一首诗保存两种读法"
                      : "选择两个结果，查看差异"}
                  </h3>
                  <p>请从诗库打开诗歌，自动结果与人工读法都会出现在这里。</p>
                </div>
              )}
            </section>
          </>
        )}
        {page === "settings" && (
          <>
            <div className="page-heading">
              <div>
                <div className="eyebrow">WORKBENCH SETTINGS</div>
                <h1>设置与模型</h1>
                <p>基础分析可离线使用。预训练模型需要先安装到本机。</p>
              </div>
            </div>
            <div className="settings-grid">
              <section className="panel settings-panel">
                <h2>本地模型</h2>
                {models.map((m) => (
                  <article className="model-card" key={m.id}>
                    <div>
                      <h3>{m.name}</h3>
                      <span className={"tag " + (m.available ? "ready" : "")}>
                        {m.available ? "模型包已登记" : "未安装"}
                      </span>
                    </div>
                    {m.manifest ? (
                      <p>
                        {m.manifest.version} · {m.manifest.runtime}
                        <br />
                        <a
                          href={m.manifest.source}
                          target="_blank"
                          rel="noreferrer"
                        >
                          模型来源 ↗
                        </a>
                      </p>
                    ) : (
                      <>
                        <p>
                          运行安装工具后刷新模型状态。启动分析时会校验文件；模型失败会明确报错。
                        </p>
                        <code>
                          uv run python research/prepare_models.py {m.id}
                        </code>
                      </>
                    )}
                  </article>
                ))}
                <button
                  className="button subtle"
                  onClick={() =>
                    void act("刷新模型", async () =>
                      setModels(await api<Model[]>("/models")),
                    )
                  }
                >
                  刷新模型状态
                </button>
                <h3>本地存储</h3>
                <code className="data-path">{settings?.data_dir}</code>
                <p className="muted">
                  更换数据目录：启动时传入 --data-dir 路径。SQLite
                  保存文本与读法，models 子目录保存模型。
                </p>
              </section>
              <section className="panel settings-panel">
                <h2>可选在线模型</h2>
                {settings && (
                  <>
                    <label className="checkbox-label">
                      <input
                        type="checkbox"
                        checked={settings.online_enabled}
                        onChange={(e) =>
                          setSettings({
                            ...settings,
                            online_enabled: e.target.checked,
                          })
                        }
                      />
                      启用在线候选读法与评语
                    </label>
                    <p className="muted">
                      保存设置后，工作台会出现单独的在线建议按钮。仅在点击时发送原文。
                    </p>
                    <label>
                      兼容 Chat Completions 的 API 地址
                      <input
                        aria-label="在线 API 地址"
                        placeholder="https://your-service.example/v1"
                        value={settings.online_base_url}
                        onChange={(e) =>
                          setSettings({
                            ...settings,
                            online_base_url: e.target.value,
                          })
                        }
                      />
                    </label>
                    <label>
                      模型名称
                      <input
                        aria-label="在线模型名称"
                        value={settings.online_model}
                        onChange={(e) =>
                          setSettings({
                            ...settings,
                            online_model: e.target.value,
                          })
                        }
                      />
                    </label>
                    <p className="muted">
                      密钥状态：
                      {settings.api_key_configured ? "后端已配置" : "尚未配置"}
                      。启动服务前设置环境变量 <code>POETRY_LLM_API_KEY</code>
                      。密钥不会进入浏览器或研究导出。
                    </p>
                    <button
                      className="button primary"
                      disabled={!!busy}
                      onClick={() =>
                        void act("保存设置", async () => {
                          setSettings(
                            await api<Settings>(
                              "/settings",
                              {
                                online_enabled: settings.online_enabled,
                                online_base_url: settings.online_base_url,
                                online_model: settings.online_model,
                              },
                              "PUT",
                            ),
                          );
                          setNotice("设置已保存。");
                        })
                      }
                    >
                      保存设置
                    </button>
                  </>
                )}
                <div className="settings-note">
                  <h3>关于分析结果</h3>
                  <p>
                    声调曲线是读音规则的可视化，不代表实测朗读。停顿是一种读法；每次人工修改都可以另存。这里展示研究指标，不计算文学质量总分。
                  </p>
                </div>
              </section>
            </div>
          </>
        )}
      </main>
      <footer className="app-footer">
        <span>诗律 / POETRY RHYTHM LAB</span>
        <span>{busy ? `${busy}…` : "一首诗，可以有不止一种声音。"}</span>
        <span>本地保存 · 可解释分析</span>
      </footer>
      <input
        ref={txtInput}
        type="file"
        accept=".txt,text/plain"
        multiple
        hidden
        onChange={(e) => {
          const files = e.target.files;
          void act("导入诗歌", () => importTexts(files));
          e.target.value = "";
        }}
      />
      <input
        ref={annInput}
        type="file"
        accept=".json,application/json"
        hidden
        onChange={(e) => {
          const file = e.target.files?.[0];
          void act("导入标注", () => importAnnotations(file));
          e.target.value = "";
        }}
      />
    </div>
  );
}

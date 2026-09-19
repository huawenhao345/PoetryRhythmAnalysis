import { line as d3line, curveMonotoneX } from "d3-shape";
import { scaleLinear } from "d3-scale";
import type { Result } from "./types";

const contour: Record<number, number[]> = {
  1: [5, 5],
  2: [3, 5],
  3: [2, 1, 4],
  4: [5, 1],
};
export function RhythmChart({
  result,
  selected,
  onSelect,
}: {
  result: Result;
  selected: string[];
  onSelect: (ids: string[]) => void;
}) {
  const chars = new Map(result.document.characters.map((c) => [c.id, c]));
  const pron = new Map(
    result.effective_pronunciations.map((p) => [p.character_id, p]),
  );
  const boundaries = new Map(
    result.effective_boundaries.map((b) => [b.character_id, b]),
  );
  const longest = Math.max(
    12,
    ...result.lines.map((l) => l.character_ids.length),
  );
  const width = Math.max(640, longest * 38 + 160);
  const y = scaleLinear().domain([1, 5]).range([47, 12]);
  const path = d3line<[number, number]>().curve(curveMonotoneX);
  return (
    <div className="chart-scroll">
      <svg
        className="rhythm-chart"
        viewBox={`0 0 ${width} ${result.lines.length * 119 + 30}`}
        style={{ minWidth: width }}
        role="img"
        aria-label="字位对齐的声调示意与节奏骨架"
      >
        <text x="20" y="16" className="svg-caption">
          诗行 / 汉字字位
        </text>
        <text x={width - 80} y="16" className="svg-caption">
          韵组
        </text>
        {result.lines.map((l, i) => {
          const top = 33 + i * 119;
          const startStanza =
            i === 0 || l.stanza_id !== result.lines[i - 1].stanza_id;
          return (
            <g key={l.line_id} transform={`translate(0,${top})`}>
              {startStanza && (
                <line
                  x1="18"
                  x2={width - 22}
                  y1="0"
                  y2="0"
                  className="stanza-rule"
                />
              )}
              <text x="22" y="43" className="line-number">
                {String(i + 1).padStart(2, "0")}
              </text>
              {[1, 3, 5].map((t) => (
                <line
                  key={t}
                  x1="70"
                  x2={width - 90}
                  y1={y(t)}
                  y2={y(t)}
                  className="chart-grid"
                />
              ))}
              {l.character_ids.map((id, j) => {
                const p = pron.get(id);
                const tone =
                  result.options.tone_mode === "sandhi"
                    ? p?.surface_tone
                    : p?.tone;
                const b = boundaries.get(id);
                const active = selected.includes(id);
                const x = 74 + j * 38;
                const color = id === l.tail_id ? l.rhyme_color : "#34584a";
                const points = contour[tone || 0]?.map(
                  (v, k, a) =>
                    [x + 3 + (k * 23) / (a.length - 1), y(v)] as [
                      number,
                      number,
                    ],
                );
                return (
                  <g
                    key={id}
                    role="button"
                    tabIndex={0}
                    aria-label={`选择${chars.get(id)?.text}，${p?.pinyin || "未知读音"}`}
                    className="chart-character"
                    onClick={() => onSelect([id])}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        onSelect([id]);
                      }
                    }}
                  >
                    <title>
                      {chars.get(id)?.text} · {p?.pinyin || "未知"} ·{" "}
                      {p?.source}
                      {p?.sandhi_rule ? ` · ${p.sandhi_rule}` : ""}
                    </title>
                    <rect
                      x={x - 3}
                      y="6"
                      width="35"
                      height="87"
                      rx="5"
                      fill={active ? "#e5ebdf" : "transparent"}
                    />
                    {points ? (
                      <path
                        d={path(points) || ""}
                        fill="none"
                        stroke={color}
                        strokeWidth="2.3"
                        strokeLinecap="round"
                      />
                    ) : (
                      <text x={x + 8} y="33" fill="#879185">
                        {tone === 5 ? "·" : "?"}
                      </text>
                    )}
                    <text
                      x={x + 15}
                      y="69"
                      textAnchor="middle"
                      className="svg-han"
                      fill={color}
                    >
                      {chars.get(id)?.text}
                    </text>
                    <text
                      x={x + 15}
                      y="85"
                      textAnchor="middle"
                      className="svg-pinyin"
                    >
                      {p?.pinyin || "—"}
                    </text>
                    {b && b.level >= result.options.boundary_level && (
                      <line
                        x1={x + 34}
                        x2={x + 34}
                        y1="10"
                        y2="74"
                        stroke={b.source === "manual" ? "#bd593f" : "#a6ad9e"}
                        strokeWidth={b.level === 3 ? 2 : 1}
                        strokeDasharray={b.level === 1 ? "2 3" : undefined}
                      />
                    )}
                  </g>
                );
              })}
              <text x="77" y="105" className="svg-skeleton">
                {l.rhythm}{" "}
                <tspan fill="#92988e"> · [{l.lengths.join(", ")}]</tspan>
              </text>
              <g
                role="button"
                tabIndex={0}
                aria-label={`韵组${l.rhyme_label}第${i + 1}行`}
                onClick={() =>
                  onSelect(
                    result.rhyme_groups.find((g) =>
                      g.line_ids.includes(l.line_id),
                    )?.character_ids || (l.tail_id ? [l.tail_id] : []),
                  )
                }
                onKeyDown={(e) => {
                  if (e.key === "Enter") onSelect(l.tail_id ? [l.tail_id] : []);
                }}
              >
                <rect
                  x={width - 77}
                  y="28"
                  width="32"
                  height="32"
                  rx="16"
                  fill={l.rhyme_color + "17"}
                />
                <text
                  x={width - 61}
                  y="50"
                  textAnchor="middle"
                  fill={l.rhyme_color}
                  fontSize="18"
                >
                  {l.rhyme_label}
                </text>
              </g>
            </g>
          );
        })}
      </svg>
    </div>
  );
}

export function RhymeChart({
  result,
  onSelect,
}: {
  result: Result;
  onSelect: (ids: string[]) => void;
}) {
  const chars = new Map(result.document.characters.map((c) => [c.id, c]));
  const width = Math.max(640, 620 + result.rhyme_groups.length * 15);
  return (
    <div className="rhyme-view">
      <div className="chart-scroll">
        <svg
          viewBox={`0 0 ${width} ${result.lines.length * 56 + 32}`}
          role="img"
          aria-label="跨行押韵关系"
          style={{ minWidth: width }}
        >
          {result.rhyme_groups.map((group, gi) => {
            const positions = group.line_ids.map(
              (id) => result.lines.findIndex((l) => l.line_id === id) * 56 + 28,
            );
            return (
              <g key={group.id} onClick={() => onSelect(group.character_ids)}>
                <path
                  d={`M 445 ${positions[0]} H ${480 + gi * 15} V ${positions.at(-1)} H 445`}
                  fill="none"
                  stroke={group.color}
                  strokeWidth="2"
                />
                {positions.map((pos) => (
                  <line
                    key={pos}
                    x1="445"
                    x2={480 + gi * 15}
                    y1={pos}
                    y2={pos}
                    stroke={group.color}
                  />
                ))}
              </g>
            );
          })}
          {result.lines.map((l, i) => (
            <g key={l.line_id} transform={`translate(0,${i * 56})`}>
              <text x="12" y="34" className="line-number">
                {String(i + 1).padStart(2, "0")}
              </text>
              <text x="49" y="34" className="rhyme-line">
                {Array.from(l.text).slice(0, 16).join("")}
                {Array.from(l.text).length > 16 ? "…" : ""}
              </text>
              <g
                role="button"
                tabIndex={0}
                onClick={() => onSelect(l.tail_id ? [l.tail_id] : [])}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && l.tail_id) onSelect([l.tail_id]);
                }}
                aria-label={`韵脚${l.tail_id ? chars.get(l.tail_id)?.text : "无"}`}
              >
                <circle cx="420" cy="28" r="18" fill={l.rhyme_color + "17"} />
                <text x="420" y="35" textAnchor="middle" fill={l.rhyme_color}>
                  {l.tail_id ? chars.get(l.tail_id)?.text : "—"}
                </text>
              </g>
              <text x={width - 95} y="34" fill={l.rhyme_color} fontSize="13">
                {l.rhyme_label} · {l.rhyme_key || "未知"}
              </text>
            </g>
          ))}
        </svg>
      </div>
      <div className="rhyme-legend">
        {result.rhyme_groups.length ? (
          result.rhyme_groups.map((g) => (
            <button
              key={g.id}
              className="group-chip"
              onClick={() => onSelect(g.character_ids)}
            >
              <i style={{ background: g.color }} />
              {g.label} / {g.key} · {g.line_ids.length} 行 ·{" "}
              {g.same_character ? "同字复现" : "含不同字同韵"}
            </button>
          ))
        ) : (
          <p className="muted">当前范围内没有重复韵组。孤立韵脚以 x 标记。</p>
        )}
      </div>
    </div>
  );
}

export function Metrics({
  result,
  onSelect,
}: {
  result: Result;
  onSelect: (ids: string[]) => void;
}) {
  const names: Record<string, string> = {
    rhythm: "节奏",
    text: "字词",
    line_start: "行首",
    line_end: "行尾",
  };
  return (
    <>
      <div className="metric-grid">
        {result.metrics.map((m) => (
          <button
            className="metric-card"
            key={m.key}
            onClick={() => onSelect(m.character_ids)}
          >
            <span>{m.label}</span>
            <strong>{metricValue(m.value, m.unit)}</strong>
            <p>{m.definition}</p>
          </button>
        ))}
      </div>
      <div className="section-label">
        结构复现{" "}
        <span>文本片段最长 8 字，最多显示 30 组；声音重复见尾韵关系</span>
      </div>
      <div className="repeat-list">
        {result.repetitions.map((r, i) => (
          <button key={i} onClick={() => onSelect(r.occurrences.flat())}>
            <span className="tag">{names[r.kind]}</span>
            <strong>{r.value}</strong>
            <span>{r.occurrences.length} 处 ↗</span>
          </button>
        ))}
        {!result.repetitions.length && (
          <p className="muted">未发现当前规则定义下的结构复现。</p>
        )}
      </div>
    </>
  );
}
export function metricValue(
  value: number | number[] | Record<string, number>,
  unit = "",
) {
  if (Array.isArray(value)) return value.join(" · ");
  if (typeof value === "object")
    return Object.entries(value)
      .map(
        ([k, v]) =>
          `${k === "unknown" ? "未知" : k === "5" ? "轻声" : k + "声"} ${v}`,
      )
      .join(" / ");
  return unit === "比例"
    ? `${(value * 100).toFixed(1)}%`
    : `${value}${unit === "边界/字" ? "" : " " + unit}`;
}

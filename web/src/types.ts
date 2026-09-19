export interface Options {
  boundary_provider: "rules" | "ernie";
  pronunciation_provider: "dictionary" | "g2pw";
  boundary_level: 1 | 2 | 3;
  rhyme_system: "tongyun" | "strict";
  rhyme_scope: "stanza" | "poem";
  tone_mode: "lexical" | "sandhi";
  reading_mode: "modern" | "classical";
}
export const defaults: Options = {
  boundary_provider: "rules",
  pronunciation_provider: "dictionary",
  boundary_level: 2,
  rhyme_system: "tongyun",
  rhyme_scope: "stanza",
  tone_mode: "lexical",
  reading_mode: "modern",
};
export interface Character {
  id: string;
  offset: number;
  text: string;
  line_id: string;
  stanza_id: string;
  han_index: number | null;
}
export interface Annotation {
  boundaries: Record<string, number>;
  pronunciations: Record<string, string>;
}
export const emptyAnnotations = (): Annotation => ({
  boundaries: {},
  pronunciations: {},
});
export interface Boundary {
  character_id: string;
  level: number;
  source: string;
  utterance_end: boolean;
  raw_label?: string;
  probability?: number;
}
export interface Pronunciation {
  character_id: string;
  pinyin: string | null;
  tone: number | null;
  surface_tone: number | null;
  final: string | null;
  source: string;
  sandhi_rule: string | null;
}
export interface Line {
  line_id: string;
  stanza_id: string;
  text: string;
  segmented_text: string;
  rhythm: string;
  lengths: number[];
  character_ids: string[];
  tail_id: string | null;
  rhyme_key: string | null;
  rhyme_label: string;
  rhyme_color: string;
}
export interface Metric {
  key: string;
  label: string;
  value: number | number[] | Record<string, number>;
  unit: string;
  definition: string;
  character_ids: string[];
}
export interface Result {
  document: {
    text: string;
    content_hash: string;
    characters: Character[];
    lines: {
      id: string;
      text: string;
      stanza_id: string;
      character_ids: string[];
    }[];
    stanza_ids: string[];
  };
  options: Options;
  predictions: {
    boundaries: Boundary[];
    pronunciations: Pronunciation[];
    provenance: Record<string, string>;
    warnings: string[];
  };
  annotations: Annotation;
  effective_boundaries: Boundary[];
  effective_pronunciations: Pronunciation[];
  lines: Line[];
  rhyme_groups: {
    id: string;
    label: string;
    key: string;
    color: string;
    character_ids: string[];
    line_ids: string[];
    same_character: boolean;
  }[];
  repetitions: { kind: string; value: string; occurrences: string[][] }[];
  metrics: Metric[];
  provenance: Record<string, string>;
}
export interface Revision {
  id: string;
  poem_id: string;
  text: string;
  content_hash: string;
  created_at: string;
}
export interface Poem {
  id: string;
  title: string;
  author: string;
  latest_revision: Revision;
  revision_count: number;
}
export interface Run {
  id: string;
  revision_id: string;
  status: string;
  stage: string;
  error: string | null;
  result: Result | null;
  options: Options;
  created_at: string;
}
export interface Reading {
  id: string;
  revision_id: string;
  run_id: string;
  name: string;
  notes: string;
  result: Result;
  created_at: string;
}
export interface Bundle {
  poem: Poem;
  revision: Revision;
  run_id: string;
  reading_id: string | null;
  result: Result;
  reading_name: string | null;
  notes: string;
}
export interface Comparison {
  left: Bundle;
  right: Bundle;
  boundary_changes: { character_id: string; before: number; after: number }[];
  pronunciation_changes: {
    character_id: string;
    before: string;
    after: string;
  }[];
}
export interface Suggestion {
  run_id: string;
  content_hash: string;
  provider: string;
  suggestion: {
    boundaries: Record<string, number>;
    commentary: string;
    evidence: { quote: string; character_ids: string[] }[];
  };
}
export interface Settings {
  online_enabled: boolean;
  online_base_url: string;
  online_model: string;
  data_dir: string;
  api_key_configured: boolean;
}
export interface Model {
  id: string;
  name: string;
  available: boolean;
  manifest: {
    version: string;
    source: string;
    runtime: string;
    notes: string;
  } | null;
}

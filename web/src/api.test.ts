import { describe, expect, it } from "vitest";
import { pngWithMetadata } from "./api";
import { metricValue } from "./Visuals";

describe("research exports", () => {
  it("embeds UTF-8 metadata without altering original PNG chunks", () => {
    const original = Uint8Array.from([
      137, 80, 78, 71, 13, 10, 26, 10, 0, 0, 0, 0, 73, 69, 78, 68, 174, 66, 96,
      130,
    ]);
    const metadata = JSON.stringify({
      title: "风𠀀",
      revision_id: "rev-1",
      options: { tone_mode: "lexical" },
    });
    const output = pngWithMetadata(original, metadata);
    expect(output.subarray(0, 8)).toEqual(original.subarray(0, 8));
    expect(output.subarray(-12)).toEqual(original.subarray(-12));
    const view = new DataView(output.buffer);
    const length = view.getUint32(8);
    expect(new TextDecoder().decode(output.subarray(12, 16))).toBe("iTXt");
    expect(
      new TextDecoder().decode(output.subarray(16, 16 + length)),
    ).toContain(metadata);
    expect(output.length).toBe(original.length + length + 12);
  });
  it("displays zero rhyme coverage honestly and labels neutral tones", () => {
    expect(metricValue(0, "比例")).toBe("0.0%");
    expect(metricValue({ 5: 2, unknown: 1 })).toContain("轻声 2");
    expect(metricValue([2, 6])).toBe("2 · 6");
  });
});

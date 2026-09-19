export async function api<T>(
  path: string,
  body?: unknown,
  method = body === undefined ? "GET" : "POST",
): Promise<T> {
  const response = await fetch("/api/v1" + path, {
    method,
    headers: body === undefined ? {} : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new Error(
      typeof data.detail === "string"
        ? data.detail
        : `请求失败（${response.status}）：请检查输入格式。`,
    );
  }
  return response.json();
}
export function download(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
// PNG iTXt is UTF-8. Embed the complete research bundle so a bitmap retains its provenance.
export function pngWithMetadata(png: Uint8Array, metadata: string): Uint8Array {
  const data = new TextEncoder().encode("poetry-rhythm\0\0\0\0\0" + metadata);
  const type = new TextEncoder().encode("iTXt");
  const chunk = new Uint8Array(data.length + 12);
  new DataView(chunk.buffer).setUint32(0, data.length);
  chunk.set(type, 4);
  chunk.set(data, 8);
  let crc = 0xffffffff;
  for (const byte of chunk.subarray(4, chunk.length - 4)) {
    crc ^= byte;
    for (let k = 0; k < 8; k++) crc = (crc >>> 1) ^ (crc & 1 ? 0xedb88320 : 0);
  }
  new DataView(chunk.buffer).setUint32(
    chunk.length - 4,
    (crc ^ 0xffffffff) >>> 0,
  );
  const result = new Uint8Array(png.length + chunk.length);
  result.set(png.subarray(0, png.length - 12));
  result.set(chunk, png.length - 12);
  result.set(png.subarray(png.length - 12), png.length - 12 + chunk.length);
  return result;
}
export async function exportPNG(
  svg: string,
  metadata: unknown,
  filename: string,
) {
  const url = URL.createObjectURL(new Blob([svg], { type: "image/svg+xml" }));
  try {
    const img = new Image();
    img.src = url;
    await img.decode();
    const canvas = document.createElement("canvas");
    canvas.width = img.width * 2;
    canvas.height = img.height * 2;
    const ctx = canvas.getContext("2d");
    if (!ctx) throw new Error("浏览器无法创建图像");
    ctx.scale(2, 2);
    ctx.drawImage(img, 0, 0);
    const blob = await new Promise<Blob>((resolve, reject) =>
      canvas.toBlob(
        (b) => (b ? resolve(b) : reject(new Error("PNG 导出失败"))),
        "image/png",
      ),
    );
    const bytes = pngWithMetadata(
      new Uint8Array(await blob.arrayBuffer()),
      JSON.stringify(metadata),
    );
    download(
      new Blob([bytes.buffer as ArrayBuffer], { type: "image/png" }),
      filename,
    );
  } finally {
    URL.revokeObjectURL(url);
  }
}

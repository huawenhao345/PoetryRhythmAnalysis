import { expect, test } from "@playwright/test";

test("analyze, link selection, edit, undo, save, compare, export and reload", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "新建诗歌" }).click();
  await page.getByLabel("诗歌标题").fill("浏览器流程 " + Date.now());
  await page
    .getByLabel("诗歌原文")
    .fill("黑夜从大地上升起\n遮住了光明的天空\n\n远方有风");
  await page.getByRole("button", { name: "开始分析" }).click();
  await expect(
    page.getByRole("img", { name: "字位对齐的声调示意与节奏骨架" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "选择夜，ye4" }).click();
  await expect(page.locator('[data-character-id="c1"]')).toHaveClass(
    /selected/,
  );
  await page.getByRole("button", { name: "设为连续", exact: true }).click();
  await expect(page.locator('[data-character-id="c1"]')).toHaveClass(/manual/);
  await page.getByRole("button", { name: "撤销", exact: false }).click();
  await expect(page.locator('[data-character-id="c1"]')).not.toHaveClass(
    /manual/,
  );
  await page.getByRole("button", { name: "重做", exact: false }).click();
  await page.getByLabel("修正拼音").fill("ye2");
  await page.getByRole("button", { name: "应用读音" }).click();
  await page.getByLabel("读法名称").fill("停顿调整");
  await page.getByRole("button", { name: "保存为新读法" }).click();
  await expect(page.getByRole("status")).toContainText("已保存");
  const downloadEvent = page.waitForEvent("download");
  await page.getByLabel("导出研究材料").selectOption("json");
  const download = await downloadEvent;
  const stream = await download.createReadStream();
  let content = "";
  for await (const chunk of stream!) content += chunk.toString();
  const exported = JSON.parse(content);
  expect(exported.result.annotations.boundaries.c1).toBe(0);
  expect(exported.result.annotations.pronunciations.c1).toBe("ye2");
  expect(
    exported.result.predictions.pronunciations.find(
      (p: { character_id: string }) => p.character_id === "c1",
    ).pinyin,
  ).toBe("ye4");
  await page.getByRole("button", { name: "版本比较", exact: true }).click();
  await page.getByLabel("读法 A", { exact: true }).selectOption({ index: 1 });
  await page.getByLabel("读法 B", { exact: true }).selectOption({ index: 2 });
  await page.getByRole("button", { name: "比较差异" }).click();
  await expect(page.locator(".comparison-summary")).toContainText(
    "1 处停顿变化",
  );
  await expect(page.locator(".pronunciation-diffs")).toContainText("ye4 → ye2");
  await page.reload();
  await page.getByRole("button", { name: "诗库", exact: true }).click();
  await page.locator(".poem-card").first().click();
  await expect(page.getByLabel("读法版本")).toContainText("停顿调整");
  await expect(page.locator('[data-character-id="c1"]')).toHaveClass(/manual/);
  const pngEvent = page.waitForEvent("download");
  await page.getByLabel("导出研究材料").selectOption("png");
  expect((await pngEvent).suggestedFilename()).toMatch(/\.png$/);
  await page.screenshot({
    path: "test-results/workbench-desktop.png",
    fullPage: true,
  });
});

test("revision saves separately and Unicode IDs survive mobile layout", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "新建诗歌" }).click();
  await page.getByLabel("诗歌原文").fill("风从远处来");
  await page.getByRole("button", { name: "开始分析" }).click();
  await expect(
    page.getByRole("img", { name: "字位对齐的声调示意与节奏骨架" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "编辑", exact: true }).click();
  await page.getByLabel("诗歌原文").fill("风 😀 𠀀\n\n夜来");
  await expect(page.getByText("新的诗句，等待新的读法。")).toBeVisible();
  await page.getByRole("button", { name: "重新分析" }).click();
  await expect(
    page.getByRole("img", { name: "字位对齐的声调示意与节奏骨架" }),
  ).toBeVisible();
  await expect(page.getByLabel("文本版本")).toContainText("v2");
  await page.getByRole("button", { name: "标注夜，字位3" }).click();
  await expect(page.locator('[data-character-id="c7"]')).toHaveClass(
    /selected/,
  );
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.getByRole("button", { name: "重新分析" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    390,
  );
  await page.screenshot({
    path: "test-results/workbench-mobile.png",
    fullPage: true,
  });
});

test("late analysis response cannot replace new text", async ({ page }) => {
  let release!: () => void;
  let intercepted = false;
  const gate = new Promise<void>((resolve) => {
    release = resolve;
  });
  await page.route(/\/api\/v1\/runs\/[a-f0-9]+$/, async (route) => {
    const response = await route.fetch();
    if (route.request().method() === "GET" && response.ok()) {
      intercepted = true;
      await gate;
    }
    await route.fulfill({ response });
  });
  await page.goto("/");
  await page.getByRole("button", { name: "新建诗歌" }).click();
  await page.getByLabel("诗歌原文").fill("这是旧的诗行");
  await page.getByRole("button", { name: "开始分析" }).click();
  await expect.poll(() => intercepted).toBe(true);
  await page.getByLabel("诗歌原文").fill("这是新写下的诗行");
  release();
  await expect(page.getByText("新的诗句，等待新的读法。")).toBeVisible();
  await expect(page.getByLabel("诗歌原文")).toHaveValue("这是新写下的诗行");
  await expect(
    page.getByRole("img", { name: "字位对齐的声调示意与节奏骨架" }),
  ).toHaveCount(0);
});

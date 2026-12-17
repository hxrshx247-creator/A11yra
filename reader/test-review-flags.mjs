// v2 extension: "Needs your judgement" section on the Audit page.
import assert from "node:assert/strict";
import { fileURLToPath } from "node:url";
import { after, before, test } from "node:test";
import axe from "axe-core";
import { chromium } from "playwright-core";
import { register } from "./product-helpers.mjs";

const app = process.env.A11YRA_TEACHER_URL || "http://127.0.0.1:5173/";
const fixture = (name) => fileURLToPath(new URL(`../backend/fixtures/${name}.docx`, import.meta.url));
let browser;

before(async () => {
  browser = await chromium.launch({ channel: process.env.A11YRA_BROWSER_CHANNEL || (process.platform === "win32" ? "msedge" : undefined) });
});
after(async () => browser?.close());

async function scan(page) {
  await page.evaluate(axe.source);
  const violations = await page.evaluate(async () => (await window.axe.run()).violations
    .filter(({ impact }) => impact === "serious" || impact === "critical")
    .map(({ id, impact, nodes }) => ({ id, impact, targets: nodes.map((node) => node.target) })));
  assert.deepEqual(violations, [], page.url());
}

async function fitsWidth(page, width) {
  await page.setViewportSize({ width, height: 900 });
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), width, `width ${width}`);
}

async function upload(page, name) {
  await page.goto(new URL("/upload", app).href);
  await page.getByLabel("Word document (required)").setInputFiles(fixture(name));
  await page.getByRole("button", { name: "Upload document" }).click();
  await page.getByRole("progressbar", { name: "Audit progress" }).waitFor();
}

const focusedId = (page) => page.evaluate(() => document.activeElement?.getAttribute("aria-labelledby"));

test("flags are listed, keyboard navigable and can be marked reviewed", { timeout: 90_000 }, async () => {
  const page = await browser.newPage({ reducedMotion: "reduce" });
  page.setDefaultTimeout(10_000);
  try {
    await register(page, app);
    await upload(page, "review_flags");
    const section = page.getByRole("region", { name: "Needs your judgement" });
    await section.getByText("5 items need your judgement.", { exact: true }).waitFor();
    const progressBefore = await page.getByRole("progressbar", { name: "Audit progress" }).getAttribute("aria-valuetext");
    const items = section.getByRole("listitem");
    assert.equal(await items.count(), 5);
    assert.equal(await section.getByText("Needs review", { exact: true }).count(), 5);
    await scan(page);
    if (process.env.A11YRA_SCREENSHOTS) {
      await section.screenshot({ path: `${process.env.A11YRA_SCREENSHOTS}/review-flags-1280.png`, animations: "disabled" });
    }

    // One Tab stop: only the first card is focusable until arrows move focus.
    assert.deepEqual(await section.locator("article").evaluateAll((cards) => cards.map((card) => card.tabIndex)), [0, -1, -1, -1, -1]);
    await section.locator("article").first().focus();
    await page.keyboard.press("ArrowDown");
    assert.equal(await focusedId(page), "flag-float-001");
    await page.keyboard.press("End");
    assert.equal(await focusedId(page), "flag-table-001");
    await page.keyboard.press("ArrowDown");
    assert.equal(await focusedId(page), "flag-eq-001");
    await page.keyboard.press("ArrowUp");
    assert.equal(await focusedId(page), "flag-table-001");
    await page.keyboard.press("Home");
    assert.equal(await focusedId(page), "flag-eq-001");

    // Tab into the card's action and confirm by keyboard.
    await page.keyboard.press("Tab");
    assert.match(await page.evaluate(() => document.activeElement.textContent), /^I've reviewed this for Equation 1/);
    await page.keyboard.press("Enter");
    await section.getByRole("status").filter({ hasText: "marked as reviewed by you" }).waitFor();
    await section.getByText("5 items need your judgement. 1 reviewed by you.", { exact: true }).waitFor();
    assert.equal(await section.getByText("Reviewed by you", { exact: true }).count(), 1);
    await scan(page);

    // Reviewing never changes the audit, and the review is kept after a reload.
    await page.reload();
    await section.getByText("1 reviewed by you.", { exact: false }).waitFor();
    assert.equal(await page.getByRole("progressbar", { name: "Audit progress" }).getAttribute("aria-valuetext"), progressBefore);

    await section.getByRole("button", { name: "Undo review for Equation 1, paragraph 3" }).click();
    await section.getByText("5 items need your judgement.", { exact: true }).waitFor();

    for (const width of [320, 768, 1280]) await fitsWidth(page, width);
    await page.setViewportSize({ width: 360, height: 900 });
    await page.addStyleTag({ content: "html { font-size: 200%; }" });
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 360, "200% text at 360 px");
  } finally {
    await page.close();
  }
});

test("documents without risky content show an honest empty state", { timeout: 60_000 }, async () => {
  const page = await browser.newPage({ reducedMotion: "reduce" });
  page.setDefaultTimeout(10_000);
  try {
    await register(page, app);
    await upload(page, "clean");
    const section = page.getByRole("region", { name: "Needs your judgement" });
    await section.getByText("No risky content detected. A11yra only looks for four kinds; it can't see everything.").waitFor();
    await scan(page);
  } finally {
    await page.close();
  }
});

test("fix pages offer suggestions the teacher can use or replace", { timeout: 90_000 }, async () => {
  const page = await browser.newPage({ reducedMotion: "reduce" });
  page.setDefaultTimeout(10_000);
  try {
    await register(page, app);
    await upload(page, "broken");
    const documentId = new URL(page.url()).pathname.split("/").pop();
    const progressBefore = await page.getByRole("progressbar", { name: "Audit progress" }).getAttribute("aria-valuetext");

    // Image: use a suggestion by keyboard, then edit it by hand.
    await page.goto(new URL(`/fix/${documentId}/img-001`, app).href);
    const panel = page.getByRole("region", { name: "Suggested fix" });
    const first = panel.getByRole("button", { name: /^Use this suggestion/ }).first();
    await first.waitFor();
    await scan(page);
    if (process.env.A11YRA_SCREENSHOTS) {
      await page.locator(".fix-layout").screenshot({ path: `${process.env.A11YRA_SCREENSHOTS}/fix-hints-1280.png`, animations: "disabled" });
    }
    const alt = page.getByLabel("Alt text (required)");
    assert.equal(await alt.inputValue(), "", "nothing is filled in automatically");
    await first.focus();
    await page.keyboard.press("Enter");
    assert.equal(await alt.inputValue(), "The chart compares attendance across this week’s study groups.");
    assert.equal(await page.evaluate(() => document.activeElement?.id), "repair-alt");
    await panel.getByRole("status").filter({ hasText: "Copied into Alt text." }).waitFor();
    await alt.fill("Bar chart: attendance doubled from 12 on Monday to 24 on Thursday.");
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 1280);

    // Decorative hides the field; using a suggestion switches back to "Conveys information".
    await page.getByLabel("Decorative").check();
    await first.click();
    assert.equal(await page.getByLabel("Conveys information").isChecked(), true);

    // Link: several suggestions, and the teacher's own text still works.
    await page.goto(new URL(`/fix/${documentId}/link-004-001`, app).href);
    await panel.getByRole("button", { name: /^Use this suggestion\s*: Schedule$/ }).click();
    assert.equal(await page.getByLabel("New link label (required)").inputValue(), "Schedule");

    // Table: nothing to type, but the first row is shown.
    await page.goto(new URL(`/fix/${documentId}/table-001`, app).href);
    const more = panel.getByText("Nearby text and writing tips", { exact: true });
    await more.focus();
    await page.keyboard.press("Enter");
    await panel.getByText("The first row reads: Day | Room").waitFor();
    await scan(page);
    for (const width of [320, 768]) await fitsWidth(page, width);

    // Looking at suggestions never changes the audit.
    await page.goto(new URL(`/audit/${documentId}`, app).href);
    assert.equal(await page.getByRole("progressbar", { name: "Audit progress" }).getAttribute("aria-valuetext"), progressBefore);
  } finally {
    await page.close();
  }
});

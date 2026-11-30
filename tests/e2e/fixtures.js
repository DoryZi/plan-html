import { test as base, expect } from "@playwright/test";
import { spawn } from "node:child_process";
import { mkdtempSync, writeFileSync, readFileSync, existsSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { dirname } from "node:path";

const HERE = dirname(fileURLToPath(import.meta.url));
const REPO = join(HERE, "..", "..");
const SERVE = join(REPO, "serve_plan.py");
const PYTHON = process.env.PLAN_HTML_PYTHON || "python3";

const SAMPLE_PLAN = {
  title: "E2E plan",
  slug: "e2e",
  round: 1,
  rev: 0,
  goal: "Exercise the deck UI end to end",
  intents: [
    {
      id: "i1",
      title: "An existing intent",
      intent: "I want the deck to work",
      verify: { method: "e2e", command: "run", expected: "ok" },
    },
  ],
  decisions: [
    {
      id: "d1",
      title: "A fork",
      status: "needs-you",
      summary: "pick one",
      building: "stuff",
      options: ["A", "B"],
    },
  ],
  steps: [
    { id: "step-0", title: "First step", description: "do it", intent: "i1" },
    { id: "step-1", title: "Second step", description: "then this", intent: "i1" },
  ],
  finalVerify: [{ intent: "i1", method: "e2e", command: "run", expected: "ok" }],
  diagramSvg: "<rect class='node' x='10' y='10' width='140' height='48'/>",
  diagramViewBox: "0 0 200 80",
};

/**
 * `deck` fixture: writes a plan.json to a temp dir, starts serve_plan.py --live
 * on a random port, captures the URL from stderr, and exposes helpers. Tears
 * the server down after the test.
 */
export const test = base.extend({
  deck: async ({}, use) => {
    const dir = mkdtempSync(join(tmpdir(), "plan-html-e2e-"));
    const planPath = join(dir, "plan.json");
    writeFileSync(planPath, JSON.stringify(SAMPLE_PLAN));

    const proc = spawn(
      PYTHON,
      [SERVE, "--plan", planPath, "--no-open", "--live", "--host", "127.0.0.1", "--timeout", "60"],
      { stdio: ["ignore", "pipe", "pipe"] }
    );

    const stdoutLines = [];
    proc.stdout.on("data", (b) => {
      for (const ln of b.toString().split("\n")) if (ln.trim()) stdoutLines.push(ln.trim());
    });

    const url = await new Promise((resolve, reject) => {
      let buf = "";
      const onErr = (b) => {
        buf += b.toString();
        const m = buf.match(/at (http:\/\/127\.0\.0\.1:\d+)\//);
        if (m) {
          proc.stderr.off("data", onErr);
          resolve(m[1] + "/");
        }
      };
      proc.stderr.on("data", onErr);
      proc.on("exit", () => reject(new Error("server exited before ready")));
      setTimeout(() => reject(new Error("server start timeout")), 10_000);
    });

    const api = {
      url,
      dir,
      planPath,
      readPlan: () => JSON.parse(readFileSync(planPath, "utf-8")),
      writePlan: (p) => writeFileSync(planPath, JSON.stringify(p)),
      readAnswers: () => {
        const p = join(dir, "plan.answers.json");
        return existsSync(p) ? JSON.parse(readFileSync(p, "utf-8")) : null;
      },
      readQuestions: () => {
        const p = join(dir, "plan.questions.json");
        return existsSync(p) ? JSON.parse(readFileSync(p, "utf-8")) : [];
      },
      stdoutLines,
    };

    await use(api);
    proc.kill("SIGKILL");
  },
});

// ---- the deck's screens: the rail (Outcome, Decisions, Check), the Everything else drawer, the More menu

/** Go to one of the three screens from the rail at the top. */
export const rail = async (page, name) => {
  // the drawer sits over the top of the page: close it first, as a person would
  const drawer = page.getByRole("dialog", { name: "Everything else" });
  if (await drawer.isVisible()) await drawer.getByRole("button", { name: "Close" }).click();
  await page.getByRole("navigation", { name: "Plan steps" }).getByRole("button", { name: new RegExp(name) }).click();
  await expect(page.locator(`#phase${name}`)).toBeVisible();
};

/** Open Everything else (steps, findings, agent calls, the diagram, the final checks) on one of its tabs. */
export const everything = async (page, tab) => {
  const drawer = page.getByRole("dialog", { name: "Everything else" });
  if (!(await drawer.isVisible())) await page.getByRole("button", { name: /^Everything else/ }).first().click();
  await drawer.getByRole("tab", { name: new RegExp(`^${tab}`) }).click();
};

/** Open the More menu (Summary, How it works, Interview me, Upload transcript, the theme). */
export const more = async (page) => {
  const menu = page.locator("#moreMenu");
  if (!(await menu.isVisible())) await page.getByRole("button", { name: "More", exact: true }).click();
  await expect(menu).toBeVisible();
};

/** Show the Decisions screen in All view: every decision card listed, collapsed. */
export const allView = async (page) => {
  await rail(page, "Decisions");
  await page.locator("#viewSeg").getByRole("button", { name: "All", exact: true }).click();
};

/** Open a card (if it is closed) by clicking its title. */
export const openCard = async (card) => {
  if (!((await card.getAttribute("class")) || "").split(/\s+/).includes("open")) await card.locator(".card-title").click();
  await expect(card).toHaveClass(/(^|\s)open(\s|$)/);
};

/** Answer a decision with its first option row, from the Decisions screen in All view. */
export const answerDecision = async (page, id) => {
  await allView(page);
  const card = page.locator(`#decisions .card[data-id="${id}"]`);
  await openCard(card);
  await card.locator(".opts .opt").first().click();
};

/** Open the Why fold of an open decision card (building, tradeoffs and the rest wait in it, closed). */
export const openWhy = async (card) => {
  const fold = card.locator("details.why-fold");
  if ((await fold.getAttribute("open")) === null) await fold.locator("summary").click();
  await expect(fold).toHaveAttribute("open", "");
};

/** Ask the agent from an open decision card: its one box, then Ask. */
export const askOnCard = async (card, text) => {
  await card.getByRole("textbox", { name: /Your answer, or a question/ }).fill(text);
  await card.getByRole("button", { name: "Ask", exact: true }).click();
};

/** Press "That is right" on an Outcome row. */
export const agreeIntent = async (page, id) => {
  await rail(page, "Outcome");
  await page.locator(`#intents .card[data-id="${id}"] .card-head`).getByRole("button", { name: "That is right" }).click();
};

/** The first event the deck sent to the agent with this action (send-round, finalize), or null. */
export const sentEvent = (deck, action) =>
  deck.stdoutLines.map((l) => { try { return JSON.parse(l); } catch { return null; } })
    .filter(Boolean).find((e) => e.action === action) || null;

export { expect };

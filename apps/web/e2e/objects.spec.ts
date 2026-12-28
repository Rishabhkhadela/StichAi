import { test, expect, type Page } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
const root = process.env.STITCHAI_ROOT!,
  out = process.env.STITCHAI_EVIDENCE || "../../outputs/phase12.1/";
const button = (p: Page, name: string) =>
  p.getByRole("button", { name, exact: true }).first();
const shot = async (p: Page, name: string) => {
  await p.evaluate(() => document.fonts.ready);
  await p.screenshot({ path: out + name + ".png", animations: "disabled" });
};
const open = (p: Page, title: string | RegExp) =>
  p.locator("summary").filter({ hasText: title }).first().click();
// Waits for the page of the next job and its finished stitches.
async function finished(p: Page, before = "") {
  await p.waitForURL((u) => u.pathname.includes("/jobs/") && u.href !== before);
  await expect(p.locator(".result")).toBeVisible({ timeout: 60000 });
  await expect(button(p, "Objects")).toBeVisible();
  return p.url();
}
async function signIn(p: Page, name: string) {
  await p.goto("/login");
  await p.getByLabel("Email address").fill(name + "@test.invalid");
  await p.getByLabel("Password").fill(process.env.STUDIO_BROWSER_TEST!);
  await button(p, "Sign in").click();
  await p.getByLabel("Workspace name").fill("Studio of " + name);
  await button(p, "Create workspace").click();
  await expect(p.locator("h1")).toHaveText("Dashboard");
}
async function upload(p: Page, name: string, width: string) {
  await button(p, "New design").click();
  await p.getByLabel("Project name").fill(name);
  await p.getByLabel("Upload artwork").setInputFiles(root + `/${name}.png`);
  await expect(p.locator(".drop img")).toBeVisible();
  await button(p, "Continue").click();
  await p.getByLabel("Design width").fill(width);
}
test("Objects, decisions and versions in the hosted editor", async ({
  page: p,
}) => {
  const failures: string[] = [];
  p.on("pageerror", (e) => failures.push(e.message));
  p.on("response", (r) => {
    if (r.status() >= 500) failures.push(r.status() + " " + r.url());
  });
  await signIn(p, "objects");
  await upload(p, "layers", "60");
  await expect(p.getByLabel("Read artwork as")).toHaveValue("auto");
  await p.getByLabel("Read artwork as").selectOption("objects");
  await shot(p, "objects-settings");
  await button(p, "Continue").click();
  await button(p, "Continue").click();
  await button(p, "Generate stitches").click();

  // 1. The artwork as drawn, with its two open decisions.
  const first = await finished(p);
  await button(p, "Objects").click();
  await expect(
    p.getByText("follows the artwork without changes"),
  ).toBeVisible();
  const offers = p.getByText(/^Offered changes/);
  await expect(offers).toBeVisible();
  const accept = p.getByRole("button", {
    name: "Make a version with this change",
  });
  await expect(accept.first()).toBeDisabled();
  await shot(p, "objects-offers");
  for (const title of [/^Threads/, /^Sewing order/, /^Machines/])
    await open(p, title);
  await expect(p.getByText("Test only").first()).toBeVisible();
  await shot(p, "objects-details");
  const audit = await new AxeBuilder({ page: p })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
    .analyze();
  expect(
    audit.violations.map((v) => [v.id, v.nodes.map((n) => n.target)]),
  ).toEqual([]);

  // 2. One of the two marks only. The other one stays open.
  const marks = p.locator("section.panel").filter({ hasText: "of 2 places" });
  await marks.locator("summary").click();
  await marks.getByLabel(/^Place 2/).uncheck();
  await marks.getByLabel("I accept this change to my artwork").check();
  await marks
    .getByRole("button", { name: "Make a version with this change" })
    .click();
  const second = await finished(p, first);
  await button(p, "Objects").click();
  await expect(p.getByText(/^Changed in this version/)).toBeVisible();
  await expect(
    p.getByText("Not approved yet.", { exact: false }),
  ).toBeVisible();

  // 3. All small changes together, then the owner's approval.
  await open(p, /^Versions to compare/);
  await shot(p, "objects-compare");
  await open(p, "Three ways to sew it");
  await button(p, "Prepare Professional Embroidery").click();
  await finished(p, second);
  await button(p, "Objects").click();
  await open(p, /^Versions to compare/);
  await expect(p.locator("table th button")).toHaveCount(3);
  const versions = p
    .locator("table")
    .filter({ hasText: "Outside the drawing" });
  await expect(versions).toContainText("Other color, edges included");
  await expect(versions).not.toContainText("…");
  await expect(versions).not.toContainText("undefined");
  await shot(p, "objects-three-versions");
  await button(p, "Approve this artwork").click();
  await expect(p.getByText(/^Approved on/)).toBeVisible();
  await p.reload();
  await finished(p);
  await button(p, "Objects").click();
  await expect(p.getByText(/^Approved on/)).toBeVisible();

  // 4. The first version is still what it was.
  await p.goto(first);
  await finished(p);
  await button(p, "Objects").click();
  await expect(
    p.getByText("follows the artwork without changes"),
  ).toBeVisible();

  // 5. Usable on a phone without sideways scrolling.
  await p.setViewportSize({ width: 390, height: 844 });
  await shot(p, "objects-phone");
  expect(
    await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
  ).toBe(true);
  expect(failures).toEqual([]);
});

test("Disputed places, sizes and the production version", async ({
  page: p,
}) => {
  const failures: string[] = [];
  p.on("pageerror", (e) => failures.push(e.message));
  await signIn(p, "places");
  await upload(p, "pale", "80");
  await p.getByLabel("Read artwork as").selectOption("objects");
  await button(p, "Continue").click();
  await button(p, "Continue").click();
  await button(p, "Generate stitches").click();

  // 1. Pale paint waits for a person. Nothing is chosen beforehand.
  const first = await finished(p);
  await button(p, "Objects").click();
  await open(p, /^Artwork or cloth/);
  const map = p.getByRole("img", { name: "Artwork with the disputed places" });
  await expect(map.locator("polygon").first()).toBeVisible();
  const decide = p.getByRole("button", { name: /^Make a version with \d/ });
  await expect(decide).toBeDisabled();
  await expect(p.locator('fieldset input[type="radio"]:checked')).toHaveCount(
    0,
  );
  await map.scrollIntoViewIfNeeded();
  await shot(p, "places-open");
  for (const box of await p.getByLabel("Artwork: it has to be sewn").all())
    await box.check();
  await decide.click();

  // 2. The decided version is sewn and compared again.
  await finished(p, first);
  await button(p, "Objects").click();
  await expect(p.getByText(/^Changed in this version/)).toBeVisible();
  await open(p, "Which size shows how much");
  await expect(p.getByText("(this version)")).toBeVisible();
  await expect(p.locator("table").first()).not.toContainText("undefined");
  await open(p, "Three ways to sew it");
  await shot(p, "places-decided");
  const audit = await new AxeBuilder({ page: p })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
    .analyze();
  expect(
    audit.violations.map((v) => [v.id, v.nodes.map((n) => n.target)]),
  ).toEqual([]);

  // 3. The first version still has its open question.
  await p.goto(first);
  await finished(p);
  await button(p, "Objects").click();
  await open(p, /^Artwork or cloth/);
  await expect(p.locator('fieldset input[type="radio"]:checked')).toHaveCount(
    0,
  );
  await p.setViewportSize({ width: 390, height: 844 });
  expect(
    await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
  ).toBe(true);
  expect(failures).toEqual([]);
});

test("A line and an opening drawn by hand get real stitches", async ({
  page: p,
}) => {
  const failures: string[] = [];
  p.on("pageerror", (e) => failures.push(e.message));
  await signIn(p, "corrections");
  await upload(p, "layers", "60");
  await p.getByLabel("Read artwork as").selectOption("objects");
  await button(p, "Continue").click();
  await button(p, "Continue").click();
  await button(p, "Generate stitches").click();
  const first = await finished(p);
  await button(p, "Objects").click();
  const correct = "Correct lines, areas, openings and threads";
  await button(p, correct).click();
  const desk = p.getByRole("dialog"),
    sheet = desk.getByRole("img", { name: "Click to correct the artwork" });
  await expect(sheet.locator("image")).toBeVisible();
  // Clicks at a place of the picture, in its pixels.
  const at = async (...places: [number, number][]) => {
    for (const [x, y] of places) {
      const spot = await sheet.evaluate(
        (svg, [x, y]) => {
          const m = (svg as SVGSVGElement).getScreenCTM()!;
          return { x: m.a * x + m.e, y: m.d * y + m.f };
        },
        [x, y],
      );
      await p.mouse.click(spot.x, spot.y);
    }
  };
  const save = desk.getByRole("button", { name: /^Sew a new version with/ });
  await expect(save).toBeDisabled();

  // 1. A line that the picture lost, with one point too many.
  await desk.getByLabel("Tool").selectOption("add_line");
  await at([100, 14], [130, 22], [145, 40], [200, 40]);
  await button(p, "Take back the last point").click();
  await button(p, "Finish").click();
  await expect(desk.getByText("Corrections · 1")).toBeVisible();
  await button(p, "Undo").click();
  await expect(desk.getByText("Corrections · 0")).toBeVisible();
  await button(p, "Redo").click();
  await expect(desk.getByText("Corrections · 1")).toBeVisible();

  // 2. Cloth that has to stay free inside the blue bar.
  await desk.getByLabel("Tool").selectOption("protect_opening");
  await at([110, 63], [138, 63], [138, 75], [110, 75]);
  await button(p, "Finish").click();
  await expect(desk.getByText("Corrections · 2")).toBeVisible();
  await shot(p, "corrections-drawn");
  await save.click();

  // 3. The new version was sewn again. Both changes are objects with stitches.
  const second = await finished(p, first);
  await button(p, "Objects").click();
  await expect(p.getByText(/^Changed in this version/)).toBeVisible();
  await expect(
    p.getByText("Not approved yet.", { exact: false }),
  ).toBeVisible();
  const compare = async (name: string) => {
    if (!(await button(p, "Compare picture and stitches").isVisible()))
      await open(p, /^Does it look right/);
    await button(p, "Compare picture and stitches").click();
    await expect(p.getByRole("dialog").locator("image").nth(1)).toBeVisible();
    await shot(p, name);
    const drawn = await p.getByRole("dialog").locator("svg path").count();
    await p.keyboard.press("Escape");
    return drawn;
  };
  const after = await compare("corrections-sewn");

  // 4. The version before stays as it was.
  await p.goto(first);
  await finished(p);
  await button(p, "Objects").click();
  await expect(
    p.getByText("follows the artwork without changes"),
  ).toBeVisible();
  expect(await compare("corrections-before")).toBeLessThan(after);
  expect(second).not.toBe(first);
  expect(failures).toEqual([]);
});

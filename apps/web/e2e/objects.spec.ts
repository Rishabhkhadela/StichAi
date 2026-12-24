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
test("Objects, decisions and versions in the hosted editor", async ({
  page: p,
}) => {
  const failures: string[] = [];
  p.on("pageerror", (e) => failures.push(e.message));
  p.on("response", (r) => {
    if (r.status() >= 500) failures.push(r.status() + " " + r.url());
  });
  await p.goto("/login");
  await p.getByLabel("Email address").fill("objects@test.invalid");
  await p.getByLabel("Password").fill(process.env.STUDIO_BROWSER_TEST!);
  await button(p, "Sign in").click();
  await p.getByLabel("Workspace name").fill("Object studio");
  await button(p, "Create workspace").click();
  await expect(p.locator("h1")).toHaveText("Dashboard");

  await button(p, "New design").click();
  await p.getByLabel("Project name").fill("Layers");
  await p.getByLabel("Upload artwork").setInputFiles(root + "/layers.png");
  await expect(p.locator(".drop img")).toBeVisible();
  await button(p, "Continue").click();
  await p.getByLabel("Design width").fill("60");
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
  await button(p, "Prepare the optimized version").click();
  await finished(p, second);
  await button(p, "Objects").click();
  await open(p, /^Versions to compare/);
  await expect(p.locator("table th button")).toHaveCount(3);
  await expect(p.locator("table")).toContainText("Other color, edges included");
  await expect(p.locator("table")).not.toContainText("…");
  await expect(p.locator("table")).not.toContainText("undefined");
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

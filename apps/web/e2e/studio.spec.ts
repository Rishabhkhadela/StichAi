import { test, expect, type Page } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { writeFileSync, renameSync } from "node:fs";
import { execFileSync } from "node:child_process";
const root = process.env.STITCHAI_ROOT!,
  out = process.env.STITCHAI_EVIDENCE || "../../outputs/phase12.1/";
const dump = (n: string, data: unknown) =>
  writeFileSync(out + n + ".json", JSON.stringify(data, null, 2));
const btn = (p: Page, name: string) =>
  p.getByRole("button", { name, exact: true }).first();
const click = async (p: Page, name: string) => btn(p, name).click();
const shot = async (p: Page, name: string) => {
  await p.evaluate(() => document.fonts.ready);
  await p.screenshot({
    path: out + name + ".png",
    animations: "disabled",
    mask: [p.locator(".tracking small").first()],
  });
};
async function login(p: Page, name = "studio") {
  await p.goto("/login");
  await p.getByLabel("Email address").fill(name + "@test.invalid");
  await p.getByLabel("Password").fill(process.env.STUDIO_BROWSER_TEST!);
  await click(p, "Sign in");
}
async function setup(p: Page, name: string) {
  await p.getByLabel("Workspace name").fill(name);
  await click(p, "Create workspace");
  await expect(p.locator("h1")).toHaveText("Dashboard");
}
async function make(
  p: Page,
  name: string,
  fixture: string,
  hero = false,
  hoop = false,
  mobile = false,
) {
  await click(p, "New design");
  await p.getByLabel("Project name").fill(name);
  if (hero && name === "Summit Club") await shot(p, "new-project");
  await p
    .getByLabel("Upload artwork")
    .setInputFiles(
      fixture === "summit"
        ? "public/summit.png"
        : root + "/" + fixture + (mobile ? ".jpg" : ".png"),
    );
  await expect(p.locator(".drop img")).toBeVisible();
  if (hero && name === "Summit Club") await shot(p, "artwork-upload");
  await click(p, "Continue");
  await p
    .getByLabel("Design width")
    .fill(hero ? "48" : fixture === "rounded" ? "26" : "30");
  // These drawings test the color region path. Automatic may complete them.
  if (/^(corridor|pointed|rounded)$/.test(fixture))
    await p.getByLabel("Read artwork as").selectOption("regions");
  if (hero && name === "Summit Club") await shot(p, "design-configuration");
  await click(p, "Continue");
  if (hero) await p.getByLabel("Strategy").selectOption("tatami");
  if (hoop) {
    await p.getByText("Hoop & machine").click();
    await p.getByLabel("Hoop width").fill("5");
  }
  await click(p, "Continue");
  const submit = p.waitForResponse(
    (r) => r.url().endsWith("/api/v1/jobs") && r.request().method() === "POST",
  );
  await click(p, "Generate stitches");
  const r = await submit;
  expect(r.status()).toBe(202);
  const job = await r.json();
  await p.waitForURL("**/jobs/" + job.id);
  if (mobile) {
    await expect(p.locator(".tracking progress")).toBeVisible();
    await shot(p, "mobile-processing");
  }
  return job;
}
async function result(p: Page) {
  await expect(p.locator(".result")).toBeVisible({ timeout: 40000 });
  await expect(p.locator(".paper img")).toBeVisible();
  await expect
    .poll(() =>
      p.locator(".paper img").evaluateAll((nodes) =>
        nodes.some((node) => {
          const img = node as HTMLImageElement;
          return (
            img.complete &&
            img.naturalWidth > 0 &&
            img.currentSrc.startsWith("blob:")
          );
        }),
      ),
    )
    .toBe(true);
}
test("Real private design workflow", async ({ page: p, browser }) => {
  const scenarios: Record<string, string> = {},
    metrics: Record<string, number> = {},
    access: Record<string, unknown> = {},
    ops = new Set<string>();
  const passed = (key: string, msg: string) => {
    scenarios[key] = msg;
    console.log(key, msg);
    dump("e2e_test_report", scenarios);
  };
  const audit = async (name: string) => {
    const r = await new AxeBuilder({ page: p })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
      .analyze();
    access[name] = {
      passes: r.passes.length,
      violations: r.violations.map((v) => ({
        id: v.id,
        impact: v.impact,
        nodes: v.nodes.map((n) => n.target),
      })),
    };
    dump("accessibility_report", access);
  };
  p.on("response", (r) => {
    if (r.status() >= 400 || r.url().includes("auth/v1"))
      console.log("http", r.status(), new URL(r.url()).pathname.slice(0, 18));
  });
  p.on("requestfailed", (r) =>
    console.log("transport", r.failure()?.errorText),
  );
  p.on("pageerror", (e) => console.log("page error", e.message.slice(0, 150)));
  p.on("response", (r) => {
    if (r.url().includes("/api/v1/"))
      ops.add(
        r.request().method() +
          " " +
          new URL(r.url()).pathname.replace(/[a-f0-9-]{36}/g, "{id}") +
          " " +
          r.status(),
      );
  });
  await p.addInitScript(() => {
    const state = window as unknown as { lcp: number };
    new PerformanceObserver((list) => {
      state.lcp = list.getEntries().at(-1)!.startTime;
    }).observe({ type: "largest-contentful-paint", buffered: true });
  });
  try {
    let t = Date.now();
    const landing = await p.goto("/");
    const csp = landing!.headers()["content-security-policy"];
    expect(csp).toContain("script-src 'self' 'nonce-");
    expect(csp.split("script-src")[1].split(";")[0]).not.toContain(
      "unsafe-inline",
    );
    const blocked = await p.request.post("/api/v1/jobs", {
      data: "x".repeat(32769),
    });
    expect(blocked.status()).toBe(413);
    const anonymous = await p.request.get("/api/v1/me");
    expect(anonymous.status()).toBe(401);
    expect(anonymous.headers()["cache-control"]).toContain("no-store");
    dump("proxy_checks", {
      nonce: true,
      script_inline: false,
      oversize: blocked.status(),
      anonymous: anonymous.status(),
      no_store: true,
    });
    await expect(p.locator(".hoop img")).toBeVisible();
    metrics.landing_ms = Date.now() - t;
    await shot(p, "landing-page");
    await audit("landing");
    await p.goto("/dashboard");
    await p.waitForURL("**/login");
    await shot(p, "login");
    await audit("login");
    await login(p);
    await setup(p, "Alpine Studio");
    const first = await make(p, "Summit Club", "summit", true);
    await expect(p.locator(".tracking progress")).toBeVisible();
    await shot(p, "processing-job");
    t = Date.now();
    await p.reload();
    await expect(p.locator(".stage")).toBeVisible();
    metrics.studio_init_ms = Date.now() - t;
    await result(p);
    metrics.processing_reload_to_preview_ms = Date.now() - t;
    Object.assign(
      metrics,
      await p.evaluate(() => {
        const resources = performance.getEntriesByType(
          "resource",
        ) as PerformanceResourceTiming[];
        return {
          source_fetch_ms: resources.find((r) => r.name.endsWith("/source"))
            ?.duration,
          job_get_ms: resources.find((r) => /jobs[/][a-f0-9-]+$/.test(r.name))
            ?.duration,
          artifact_fetch_ms: resources.find((r) =>
            r.name.includes("/artifacts/"),
          )?.duration,
        };
      }),
    );
    passed("R", "Reload recovered the submitted job and its real result");
    await expect(p.locator(".result")).toContainText("Rejected");
    await expect(p.getByAltText("Realistic preview")).toBeVisible();
    await result(p);
    await shot(p, "studio-editor");
    const fileRequest = p.waitForResponse(
      (r) => r.url().includes("/artifacts?") && r.status() === 200,
    );
    t = Date.now();
    await p.reload();
    await result(p);
    await expect(btn(p, "Simulation")).toBeEnabled();
    metrics.completed_studio_ms = Date.now() - t;
    const resources = await p.evaluate(() =>
      performance
        .getEntriesByType("resource")
        .map((r) => ({ name: r.name, duration: r.duration })),
    );

    const fileList = await (await fileRequest).json();
    const sceneId = fileList.find(
      (f: { name: string }) => f.name === "simulation_scene.json",
    ).id;
    metrics.scene_fetch_ms = resources.find((r) =>
      r.name.includes(sceneId),
    )!.duration;
    await audit("studio");
    t = Date.now();
    await click(p, "Technical");
    await result(p);
    metrics.switch_ms = Date.now() - t;
    await shot(p, "technical-preview");
    await click(p, "Realistic");
    await result(p);
    await shot(p, "realistic-preview");
    await click(p, "Compare");
    await p.getByLabel("Split position").fill("44");
    await shot(p, "artwork-comparison");
    await click(p, "Side by side");
    await expect(p.locator(".pair img")).toHaveCount(2);
    await click(p, "Simulation");
    await p.getByLabel("Timeline").fill("60");
    await click(p, "Play");
    await p.waitForTimeout(450);
    await click(p, "Pause");
    expect(Number(await p.getByLabel("Timeline").inputValue())).toBeGreaterThan(
      60,
    );
    await shot(p, "simulation-playback");
    await click(p, "Thread block 2");
    await shot(p, "thread-blocks");
    await expect(p.getByLabel("Timeline")).not.toHaveValue("0");
    await p.getByLabel("Top", { exact: true }).uncheck();
    await p.getByLabel("Top", { exact: true }).check();
    await p.locator(".stage").focus();
    await p.keyboard.press("ArrowRight");
    await click(p, "Validation");
    await shot(p, "validation-panel");
    await click(p, "Export");
    await expect(p.getByText(/dst unavailable/i)).toBeDisabled();
    await expect(p.getByText("design.stai", { exact: false })).toBeVisible();
    await shot(p, "rejected-export");
    await click(p, "Close");
    passed(
      "B",
      "Multicolor trim rejected. Native artifact available, DST disabled",
    );
    await click(p, "Design");
    await p.getByLabel("Design width").fill("40");
    await expect(btn(p, "Export")).toBeDisabled();
    await click(p, "Save version");
    await expect(
      p.getByLabel("Version", { exact: true }).locator("option"),
    ).toHaveCount(2);
    await p.getByTitle("Version history").click();
    await p.locator("summary").filter({ hasText: "Compare" }).first().click();
    await shot(p, "version-history");
    await expect(p.getByText(/48 → 40/)).toBeVisible();
    passed("M", "Original 48 mm version retained alongside new 40 mm settings");
    await click(p, "Dashboard");
    const duplicate = p.waitForResponse(
      (r) =>
        r.url().endsWith("/api/v1/jobs") && r.request().method() === "POST",
    );
    const job = await make(p, "Lagoon", "single");
    const req = (await duplicate).request(),
      h = await req.allHeaders();
    const copies = await Promise.all(
      [1, 2].map(() =>
        p.request.post(req.url(), {
          data: req.postData()!,
          headers: {
            authorization: h.authorization,
            "content-type": "application/json",
            "idempotency-key": h["idempotency-key"],
          },
        }),
      ),
    );
    for (const copy of copies) expect((await copy.json()).id).toBe(job.id);
    passed("J", "Two duplicate submissions resolved to the original job");
    await result(p);
    await expect(p.locator(".result")).toContainText("Exported");
    await click(p, "Simulation");
    await click(p, "Play");
    await p.waitForTimeout(250);
    await click(p, "Pause");
    await click(p, "Export");
    await shot(p, "export-dialog");
    for (const name of ["design.stai", "design.dst"]) {
      t = Date.now();
      const download = p.waitForEvent("download");
      await p.locator("button.file").filter({ hasText: name }).click();
      const file = await download;
      metrics[name + "_ms"] = Date.now() - t;
      await file.saveAs(out + name);
    }
    execFileSync(process.env.STITCHAI_PYTHON || "python", [
      "-c",
      `from stitchai_engine.stai import parse,verify
from stitchai_engine.machine_export import compile_export,Profile
from stitchai_engine.dst_reader import decode
doc=verify(parse(open('${out}design.stai','rb').read()))
data=open('${out}design.dst','rb').read()
assert decode(data)['rows'][-1][0]=='END' and compile_export(doc,Profile())[0]==data`,
    ]);
    await click(p, "Close");
    passed(
      "A",
      "Real upload, immutable version, worker, preview and verified STAI/DST downloads",
    );
    t = Date.now();
    await p.goto("/dashboard");
    await expect(p.locator(".thumb img").first()).toBeVisible();
    metrics.dashboard_ms = Date.now() - t;
    await shot(p, "dashboard");
    await audit("dashboard");
    metrics.dashboard_lcp_ms = await p.evaluate(() =>
      Reflect.get(window, "lcp"),
    );
    t = Date.now();
    await click(p, "Projects");
    await expect(p.getByText("All projects")).toBeVisible();
    metrics.projects_ms = Date.now() - t;
    await shot(p, "projects");
    await p.locator(".card").first().click();
    await click(p, "Rename");
    await p.getByLabel("Project name").fill("Lagoon Blue");
    await click(p, "Confirm rename");
    await expect(p.locator("h1")).toHaveText("Lagoon Blue");
    await click(p, "Archive");
    await click(p, "Close");
    await click(p, "Dashboard");
    for (const [key, n, fixture, reason] of [
      ["C", "review-design", "corridor", "Review"],
      ["D", "unsupported-design", "pointed", "Unsupported"],
      ["F", "hoop-overflow", "single", "hoop"],
      ["G", "quantization-rejection", "rounded", "Rounding"],
    ]) {
      await make(p, n, fixture, false, key === "F");
      await result(p);
      await expect(p.locator(".result")).toContainText(reason);
      await click(p, "Validation");
      await shot(p, n);
      await click(p, "Export");
      await expect(p.getByText(/dst unavailable/i)).toBeDisabled();
      await click(p, "Close");
      passed(key, fixture + " showed " + reason + " and no DST");
      await click(p, "Dashboard");
    }
    await click(p, "New design");
    await p.getByLabel("Upload artwork").setInputFiles({
      name: "invalid.png",
      mimeType: "image/png",
      buffer: Buffer.from("not an image"),
    });
    await click(p, "Continue");
    await expect(p.locator("p.warn")).toContainText("intact PNG");
    passed("E", "Invalid bytes rejected by server");
    p.once("dialog", (d) => d.accept());
    await p.goto("/dashboard");
    await make(p, "Stop me", "summit", true);
    await expect(p.locator(".tracking h2")).toHaveText("Running");
    const cancel = p.waitForResponse((r) => r.url().endsWith("/cancel"));
    t = Date.now();
    await click(p, "Cancel job");
    expect((await (await cancel).json()).state).toBe("CANCEL_REQUESTED");
    await expect(p.locator(".tracking h2")).toHaveText("Cancelled");
    await expect(btn(p, "Export")).toBeDisabled();
    metrics.cancel_to_terminal_ms = Date.now() - t;
    passed("H", "Cancellation reached terminal state with downloads disabled");
    await click(p, "Dashboard");
    await p.route(
      "**/api/v1/jobs",
      async (route) => {
        if (
          process.env.STITCHAI_ENV !== "test" ||
          !/[/]browser[.][a-zA-Z0-9]{8}$/.test(root)
        )
          throw Error("Use the disposable browser harness");
        renameSync(root + "/workspaces", root + "/held");
        await route.continue();
      },
      { times: 1 },
    );
    const retry = await make(p, "Restored", "single");
    await expect(btn(p, "Retry job")).toBeVisible({ timeout: 25000 });
    await expect(p.locator(".tracking")).toContainText("Private storage");
    await expect(btn(p, "Export")).toBeDisabled();
    passed(
      "P",
      "Temporary loss of private storage failed safely with export disabled",
    );
    renameSync(root + "/held", root + "/workspaces");
    const success = p.waitForResponse(
      async (r) =>
        r.url().endsWith("/jobs/" + retry.id) &&
        r.status() === 200 &&
        (await r.json()).state === "SUCCEEDED",
    );
    const retried = p.waitForResponse((r) => r.url().endsWith("/retry"));
    await click(p, "Retry job");
    const attempt = await (await retried).json();
    expect(attempt.id).toBe(retry.id);
    expect(attempt.number).toBeGreaterThan(1);
    await result(p);
    await expect(p.locator(".result")).toContainText("Exported");
    const actual = await (await success).json();
    expect(actual.number).toBeGreaterThan(attempt.number);
    passed(
      "I",
      "Restored storage and verified successful attempt " + actual.number,
    );
    await click(p, "Dashboard");
    await click(p, "Workspace settings");
    await setup(p, "Second studio");
    await expect(p.getByText("Restored")).toHaveCount(0);
    await p
      .getByLabel("Workspace", { exact: true })
      .selectOption({ label: "Alpine Studio" });
    await expect(p.getByText("Restored").first()).toBeVisible();
    const g = await browser.newPage({ baseURL: "http://127.0.0.1:3000" });
    await login(g, "guest");
    await setup(g, "Other workspace");
    await g.goto("/jobs/" + job.id);
    await expect(g.getByText(/Design unavailable/)).toBeVisible();
    await g.close();
    passed(
      "K",
      "Switch cleared project cache and separate identity could not open foreign job",
    );
    const expired = await browser.newPage({ baseURL: "http://127.0.0.1:3000" });
    const unauthorized = expired.waitForResponse(
      (r) => r.status() === 401 && r.url().includes("/api/v1/"),
    );
    await login(expired, "expired");
    await unauthorized;
    await expired.waitForURL("**/login");
    await expect(expired.getByLabel("Password")).toBeVisible();
    await expired.close();
    passed("L", "Expired signed JWT rejected by API and redirected to login");
    await p.route("**/api/v1/**", (r) => r.abort("connectionrefused"));
    await p.goto("/dashboard");
    await expect(btn(p, "Reconnect")).toBeVisible();
    await p.unroute("**/api/v1/**");
    await click(p, "Reconnect");
    await expect(p.locator(".card").first()).toBeVisible();
    passed(
      "Q",
      "Transport refusal followed by successful reconnection to real API",
    );
    await p.setViewportSize({ width: 390, height: 844 });
    await p.goto("/dashboard");
    await expect(p.locator(".card").first()).toBeVisible();
    await shot(p, "mobile-dashboard");
    await make(p, "Small screen", "straight", false, false, true);
    await result(p);
    await shot(p, "mobile-preview");
    await click(p, "Export");
    const mobileDownload = p.waitForEvent("download");
    await p.locator("button.file").filter({ hasText: "design.dst" }).click();
    expect((await mobileDownload).suggestedFilename()).toBe("design.dst");
    await click(p, "Close");
    for (const [width, height] of [
      [360, 800],
      [390, 844],
      [768, 1024],
      [1280, 800],
      [1440, 900],
      [1920, 1080],
    ]) {
      await p.setViewportSize({ width, height });
      expect(
        await p.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      ).toBe(true);
    }
    passed(
      "O",
      "Mobile JPEG upload, polling, preview and DST download. No document overflow across six sizes",
    );
    await p.goto("/projects");
    await p.locator(".card").filter({ hasText: "Small screen" }).click();
    await click(p, "Archive");
    const deletion = p.waitForResponse(
      (r) => r.request().method() === "DELETE",
    );
    await click(p, "Confirm archive");
    expect((await deletion).ok()).toBeTruthy();
    await expect(p.locator("h1")).toHaveText("Dashboard");
    await expect(p.getByText("Small screen")).toHaveCount(0);
    dump("frontend_performance", metrics);
  } finally {
    dump("integration_test_report", {
      operations: [...ops],
      browser: browser.version(),
    });
    dump("frontend_performance", metrics);
  }
});

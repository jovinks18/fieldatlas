import { execFileSync } from "node:child_process";
import { test, expect, Page } from "@playwright/test";

// Isolated fixtures only. Every record is named "Test …" and dated relative to today.
const api = "/api/v1/integrations/crm";
const folder = "../outputs/milestone-8c/";
const commercial: Record<string, string> = {
  representatives: "name start_date",
  organizations: "name owner_id acquisition_source",
  locations: "name organization_id city state",
  contacts: "organization_id role decision_maker",
  opportunities:
    "organization_id location_id owner_id stage opened_at closed_at acquisition_source amount currency",
  stage_history: "opportunity_id stage occurred_at",
  ownership_history: "opportunity_id owner_id occurred_at",
  activities:
    "kind representative_id organization_id opportunity_id contact_id occurred_at",
  tasks: "representative_id opportunity_id due_at completed_at",
  partners: "name",
  introductions: "partner_id organization_id opportunity_id occurred_at",
};
// Return the temporary browser database to a disconnected CRM between files.
function reset() {
  const script = `
import re, sqlite3, sys
assert re.search(r"fieldatlas-test-[^/]+$", sys.argv[1])
with sqlite3.connect(sys.argv[1], timeout=10) as db:
    names = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    for name in sorted(names, key=lambda n: n == "crm_runs"):
        if name.startswith("crm_") or name == "performance_settings":
            db.execute("DELETE FROM " + name)
    db.execute("""UPDATE integration_settings SET config='{}',credential_id=NULL,
        validated=NULL,status=NULL,error=NULL WHERE provider='crm'""")
`;
  execFileSync("../.venv/bin/python", [
    "-c",
    script,
    process.env.FIELDATLAS_BROWSER_STATE!,
  ]);
}
async function connect(page: Page, names: string[]) {
  const stages = { New: "open", Qualified: "open", "Demo held": "open" };
  const headers = {
    "X-Fieldatlas": "local",
    "Content-Type": "application/octet-stream",
  };
  // Earlier browser tests may hold another base URL.
  await page.request.delete(api + "/credential", { headers });
  const saved = await page.request.put(api, {
    data: {
      base_url: "https://commercial.invalid",
      stages: { ...stages, Proposal: "open", Signed: "won", Lost: "lost" },
      resources: Object.fromEntries(
        names.map((k) => [
          k,
          {
            path: "/" + k.replace("_", "-"),
            fields: Object.fromEntries(
              ["external_id", ...commercial[k].split(" ")].map((f) => [f, f]),
            ),
          },
        ]),
      ),
    },
  });
  expect(saved.ok()).toBeTruthy();
  await page.request.put(api + "/credential", {
    headers,
    data: "isolated-test-secret",
  });
  expect((await page.request.post(api + "/test")).ok()).toBeTruthy();
  expect((await page.request.post(api + "/sync")).ok()).toBeTruthy();
}
async function shot(page: Page, name: string, fixture = true, top = true) {
  for (const [width, height] of [
    [1440, 900],
    [1280, 800],
  ]) {
    await page.setViewportSize({ width, height });
    if (top) await page.locator(".perf").evaluate((el) => el.scrollTo(0, 0));
    await page.mouse.move(0, 0);
    if (fixture)
      await page.evaluate(() => {
        if (document.getElementById("test-only")) return;
        const el = document.createElement("div");
        el.id = "test-only";
        el.textContent = "TEST FIXTURE DATA · NOT REAL RESULTS";
        el.style.cssText =
          "position:fixed;bottom:12px;right:16px;z-index:2147483647;background:#97283a;color:white;font:600 12px sans-serif;padding:6px 12px;border-radius:6px";
        (document.querySelector("dialog[open]") || document.body).append(el);
      });
    await page.screenshot({
      path: folder + name + "-" + width + ".png",
      animations: "disabled",
    });
  }
  await page.evaluate(() => document.getElementById("test-only")?.remove());
  await page.setViewportSize({ width: 1440, height: 900 });
}

test.describe.serial("commercial performance", () => {
  test.use({ deviceScaleFactor: 2 });
  const errors: string[] = [];
  test.beforeEach(({ page }) => {
    page.on("pageerror", (e) => errors.push(e.message));
  });
  test.beforeAll(reset);
  test.afterAll(reset);
  test.afterEach(() => expect(errors).toEqual([]));

  test("disconnected state explains what unlocks each metric", async ({
    page,
  }) => {
    await page.goto("/");
    await page.locator("aside").getByTitle("Performance").click();
    const perf = page.locator(".perf");
    await expect(
      perf.getByRole("heading", { name: "Connect your CRM" }),
    ).toBeVisible();
    await expect(perf.locator(".perfCards")).toHaveCount(0);
    await expect(perf.locator(".perfResources li")).toHaveCount(11);
    await perf.locator("summary", { hasText: "Pipeline review" }).click();
    await expect(perf.getByText("Overdue follow-up")).toBeVisible();
    await perf.locator("summary", { hasText: "Pipeline review" }).click();
    await shot(page, "01-disconnected", false);
    await perf.getByRole("button", { name: "Set up the CRM" }).click();
    await expect(page.locator(".crm h1")).toHaveText("Custom CRM");
  });

  test("a partial CRM keeps unrelated metrics working", async ({ page }) => {
    await connect(page, [
      "opportunities",
      "representatives",
      "organizations",
      "locations",
    ]);
    await page.goto("/?page=performance&period=year");
    const tile = (k: string) => page.locator(`[data-metric="${k}"]`);
    await expect(tile("signed").locator("dd")).not.toHaveText("—");
    await expect(tile("ramp").locator("dd")).toContainText("weeks");
    await expect(tile("active_partners").locator("dd")).toHaveText(
      "Not available",
    );
    await expect(tile("outreach_demo").locator("dd")).toHaveText(
      "Not available",
    );
    await shot(page, "02-partial-performance");
    await page.getByRole("button", { name: /Data setup/ }).click();
    const dialog = page.getByRole("dialog");
    await expect(dialog).toContainText("Introductions");
    await shot(page, "03-partial-setup");
    await dialog.getByRole("button", { name: "Close" }).click();
    await page.getByRole("button", { name: "Pipeline review" }).click();
    await expect(page.locator(".perfWarn")).toContainText("Not checked");
    await expect(page.locator(".perfDeals tbody tr")).toHaveCount(1);
    await expect(page.locator(".perfDeals")).toContainText("Not available");
    await shot(page, "04-partial-pipeline");
  });

  test("populated views, filters, drill-down and thresholds", async ({
    page,
  }) => {
    await connect(page, Object.keys(commercial));
    await page.goto("/?page=performance&period=days");
    const tile = (k: string) => page.locator(`[data-metric="${k}"]`);
    await expect(page.locator(".perf")).not.toContainText("Not available");
    await expect(tile("signed").locator("dd")).toHaveText("3");
    await expect(page.locator(".perfTable")).toContainText("Ramping");
    const paint = () =>
      page.locator(".work").evaluate((el) => getComputedStyle(el).colorScheme);
    expect(await paint()).toBe("dark");
    await page.locator("aside").getByTitle("Light mode").click();
    expect(await paint()).toBe("light");
    await page.reload();
    await expect(page.locator("aside").getByTitle("Dark mode")).toBeVisible();
    expect(await paint()).toBe("light");
    await shot(page, "05-performance-light");
    await page.locator("aside").getByTitle("Dark mode").click();
    expect(await paint()).toBe("dark");
    await expect(tile("signed").locator("dd")).toHaveText("3");
    await shot(page, "05-performance");
    const about = tile("ramp").getByRole("note", { includeHidden: true });
    await expect(about).toBeHidden();
    await tile("ramp")
      .getByRole("button", { name: /^About/ })
      .click();
    await expect(about).toContainText("Coverage");
    await page.keyboard.press("Escape");
    await expect(about).toBeHidden();
    await page.getByRole("button", { name: "Territories" }).click();
    await expect(page.locator(".perfTable")).toContainText("Austin, TX");
    await page.locator(".perfTable").scrollIntoViewIfNeeded();
    await shot(page, "06-territories", true, false);
    await tile("partner_signed").locator("dd button").click();
    const dialog = page.getByRole("dialog");
    await expect(dialog).toContainText("Via Test Partner North");
    await expect(dialog.locator('[data-role="counted"]')).toHaveCount(1);
    await expect(dialog.locator('[data-role="base"]')).toHaveCount(2);
    await shot(page, "07-drill-down");
    await dialog.getByRole("button", { name: "Close" }).click();
    await page
      .getByLabel("Territory", { exact: true })
      .selectOption("Austin, TX");
    await expect(tile("signed").locator("dd")).toHaveText("1");
    await expect(tile("ramp")).toContainText("Territory filter not applied");
    await page.reload();
    await expect(tile("signed").locator("dd")).toHaveText("1");
    await page.getByRole("button", { name: "Clear" }).click();
    await expect(tile("signed").locator("dd")).toHaveText("3");

    await page.getByRole("button", { name: "Pipeline review" }).click();
    const rows = page.locator(".perfDeals tbody tr");
    await expect(rows).toHaveCount(7);
    const side = page.getByRole("region", { name: "Selected deal" });
    await expect(page.locator(".perf h1")).toHaveText(
      "Three deals need action now",
    );
    await expect(page.locator(".perfDeals thead b")).toHaveText([
      "Act now",
      "Demos coming up",
      "Going quiet",
    ]);
    await expect(side).toContainText("1 of 7");
    await shot(page, "08-pipeline");
    await side.getByRole("button", { name: "Previous" }).click();
    await expect(side).toContainText("7 of 7");
    await expect(rows.last().getByRole("button")).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    await rows.filter({ hasText: "Test Practice 11" }).click();
    await expect(side).toContainText("55 days in Proposal, limit 30");
    await expect(side.locator('[aria-current="date"]')).toContainText("Today");
    await page.getByRole("button", { name: "Group by rep" }).click();
    await expect(page.locator(".perfDeals thead b").first()).toHaveText(
      "No owner",
    );
    await expect(side.getByRole("heading").first()).toHaveText(
      "Test Practice 11",
    );
    await page.getByRole("button", { name: "Group by urgency" }).click();
    await page.getByRole("button", { name: /^Stuck/ }).click();
    await expect(rows).toHaveCount(2);
    await page.getByRole("button", { name: "Review settings" }).click();
    await dialog.getByLabel("Stage limit (days)").fill("50");
    await dialog.getByLabel("Qualified", { exact: true }).last().check();
    await dialog
      .getByLabel("Opportunities")
      .fill("https://crm.example/deals/{id}");
    await shot(page, "09-review-settings");
    await dialog.getByRole("button", { name: "Save settings" }).click();
    await expect(rows).toHaveCount(1);
    await expect(side.getByRole("link")).toHaveAttribute(
      "href",
      "https://crm.example/deals/opp11",
    );

    await page.getByRole("button", { name: "Partners", exact: true }).click();
    await expect(page.locator(".perfTable tbody tr")).toHaveCount(3);
    await expect(tile("partner_qualified").locator("dd")).not.toHaveText(
      "Not available",
    );
    await shot(page, "10-partners");
    await page.setViewportSize({ width: 390, height: 844 });
    await page.getByRole("button", { name: "Pipeline review" }).click();
    await rows.first().click();
    await expect(dialog).toContainText("Suggested next step");
    await dialog.getByRole("button", { name: "Close" }).click();
    await page
      .getByRole("button", { name: "Performance", exact: true })
      .last()
      .click();
    await expect(tile("signed")).toBeVisible();
    const overflow = await page
      .locator(".perf")
      .evaluate((el) => el.scrollWidth - el.clientWidth);
    expect(overflow).toBeLessThanOrEqual(1);
  });
});

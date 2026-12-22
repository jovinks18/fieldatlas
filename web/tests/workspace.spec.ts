import { test, expect, Page } from "@playwright/test";
async function shot(page: Page, name: string) {
  await page.mouse.move(0, 0);
  await page.screenshot({
    path: "../outputs/screenshots/" + name + ".png",
    animations: "disabled",
  });
}
async function nav(page: Page, label: string) {
  async function sidebar() {
    if (!(await page.locator("aside").isVisible()))
      await page.locator(".hamb").click();
  }
  await sidebar();
  const target = page.locator("aside").getByTitle(label, { exact: true });
  if (!(await target.isVisible())) {
    const sales = [
      "My Territory",
      "Accounts",
      "My Day",
      "Saved Lists",
    ].includes(label);
    await page
      .getByRole("button", {
        name: sales ? "Sales workspace" : "GTM workspace",
      })
      .click();
    await sidebar();
  }
  await target.click();
}
test("territory selection, clustering and named list lifecycle", async ({
  page,
}) => {
  const start = performance.now();
  await page.goto("/?page=territory");
  await expect(page.locator(".card")).toHaveCount(35);
  console.log("List ready, ms", Math.round(performance.now() - start));
  await expect(page.locator(".marker").first()).toBeVisible();
  console.log("Interactive markers, ms", Math.round(performance.now() - start));
  await page.waitForTimeout(1700);
  await shot(page, "territory");
  await page.locator(".card").first().hover();
  await expect(page.locator(".marker.highlight")).toHaveCount(1);
  const single = page.locator(".marker:not(.cluster)").first();
  await single.hover();
  await expect(page.locator(".card.hover")).toHaveCount(1);
  await single.click();
  await expect(page.locator(".mapopen")).toHaveCount(1);
  await page.getByRole("button", { name: /Select on map/ }).click();
  await expect(page.locator(".card input:checked")).toHaveCount(1);
  const selected = await page
    .locator(".card input:checked")
    .getAttribute("aria-label");
  await nav(page, "Accounts");
  await expect(page.locator("tbody input:checked")).toHaveAttribute(
    "aria-label",
    selected!,
  );
  await page.locator("tbody input:not(:checked)").first().check();
  await page.locator(".bulk").getByText("Research").click();
  await expect(page.getByRole("dialog")).toContainText("2 selected locations");
  await page.keyboard.press("Escape");
  await nav(page, "My Territory");
  await expect(page.locator(".card input:checked")).toHaveCount(2);
  await page.locator(".marker.cluster").first().click();
  await expect(page.locator(".mapopen"))
    .toHaveCount(2, { timeout: 2000 })
    .catch(async () =>
      expect(await page.locator(".mapopen").count()).toBeGreaterThan(1),
    );
  await page.getByLabel("Fit to results").click();
  await page.getByText("Save 2", { exact: true }).click();
  await page.getByLabel("List name").fill("Houston field review");
  await page.getByText("Save locations", { exact: true }).click();
  await expect(page.getByText("List saved")).toBeVisible();
  await nav(page, "Saved Lists");
  await expect(page.locator(".savedhome")).toContainText("2 locations");
  await shot(page, "saved-lists");
  await page.locator(".listGrid button").first().click();
  await page.reload();
  await expect(page.locator("tbody tr[data-site]")).toHaveCount(2);
  await shot(page, "list-detail");
  await page.getByText("Research list").click();
  await expect(page.getByRole("dialog")).toContainText("Research saved list");
  await page.keyboard.press("Escape");
  await page.getByText("Rename", { exact: true }).click();
  await page.getByLabel("List name").fill("Reviewed locations");
  await page.locator("dialog footer").getByText("Rename").click();
  await expect(page.locator(".listtitle")).toContainText("Reviewed locations");
  await page.locator('td button[aria-label^="Remove"]').first().click();
  await expect(page.locator("tbody tr[data-site]")).toHaveCount(1);
  await page.getByText("Delete", { exact: true }).click();
  await page.getByRole("button", { name: "Delete list" }).click();
  await expect(page.locator(".savedhome")).toContainText("No lists yet");
});

test("table filters, persisted settings, scoring, strategy and verification preview", async ({
  page,
}) => {
  await page.goto("/?page=accounts");
  await expect(page.locator("tbody tr[data-site]")).toHaveCount(35);
  await shot(page, "accounts");
  await page.getByText("Organizations", { exact: true }).click();
  await expect(page.locator("tbody tr[data-site]")).toHaveCount(18);
  await page.getByText("Locations", { exact: true }).click();
  await page.getByText("Columns", { exact: true }).click();
  await expect(
    page.getByLabel("Confidence", { exact: true }),
  ).not.toBeChecked();
  await page.getByLabel("Coverage", { exact: true }).check();
  await page.keyboard.press("Escape");
  await page.reload();
  await expect(page.locator("tbody tr[data-site]")).toHaveCount(35);
  await expect(page.locator("th").getByText("Confidence")).toHaveCount(0);
  await expect(page.locator("th").getByText("Coverage")).toHaveCount(1);
  await page.locator(".search input").fill("BHS");
  await expect(page.locator("tbody tr[data-site]")).toHaveCount(5);
  await page.getByText("Filters", { exact: true }).click();
  await page.getByLabel("Commercial fit min").fill("90");
  await page.getByLabel("Mapping").selectOption("true");
  await page.getByText("Apply filters").click();
  await expect(page.locator("tbody tr[data-site]")).toHaveCount(1);
  await page.reload();
  await expect(page.locator("tbody tr[data-site]")).toHaveCount(1);
  await page.locator(".namelink").click();
  await expect(page.locator("dialog")).toContainText("Commercial fit");
  await expect(page.locator("dialog")).toContainText("WellMed");
  await expect(page.locator("dialog")).toContainText("On hold");
  await expect(page.locator(".component")).toHaveCount(8);
  await shot(page, "account-detail");
  await page.keyboard.press("Escape");
  await nav(page, "Strategy");
  await expect(page.locator(".rankrow")).toHaveCount(20);
  await shot(page, "strategy");
  await page.getByLabel("right strategy").selectOption("focused");
  await expect(page.locator(".strategy .perfCards")).toContainText("0.818");
  await page
    .getByLabel("Specialty", { exact: true })
    .selectOption("cardiology");
  await expect(page.locator(".strategy .perfCards")).toContainText("0.538");
  await page
    .getByLabel("Specialty", { exact: true })
    .selectOption("orthopedic");
  await nav(page, "Verification");
  await expect(page.locator("tbody tr[data-site]")).toHaveCount(28);
  await shot(page, "verification");
  await page
    .locator(".tabs")
    .getByText("Visit ready", { exact: false })
    .first()
    .click();
  await expect(page.locator(".tablewrap")).toContainText(
    "No locations in this queue",
  );
  await page
    .locator(".tabs")
    .getByText("Conflicting evidence", { exact: false })
    .first()
    .click();
  await expect(page.locator("tbody tr[data-site]")).toHaveCount(3);
  await page.locator(".namelink").first().click();
  await page.locator(".deepDive > summary").click();
  await page.getByText("Record verification", { exact: true }).click();
  await shot(page, "record-evidence");
  await page.getByLabel("Source URL").fill("https://tops-hospital.com/");
  await page.getByLabel("Source type").selectOption("Health system");
  await page.getByLabel("Outpatient office").selectOption("unverified");
  await page
    .getByLabel("Business notes")
    .fill(
      "Hospital listing at 17080 Red Oak Dr. Outpatient office remains unverified.",
    );
  await page.getByText("Preview changes", { exact: true }).click();
  await expect(page.locator(".preview")).toContainText("On hold");
  await page.getByText("Save evidence", { exact: true }).click();
  await expect(page.locator(".detail")).toContainText(
    "Hospital listing at 17080",
  );
  await page.reload();
  await page.locator(".namelink").first().click();
  await expect(page.locator(".detail")).toContainText(
    "Hospital listing at 17080",
  );
});

for (const [width, height] of [
  [1280, 800],
  [1024, 768],
  [390, 844],
]) {
  test("responsive layout " + width, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await page.goto("/?page=territory");
    await expect(page.locator(".card").first()).toBeVisible();
    if (width > 500)
      await expect(page.locator(".marker").first()).toBeVisible();
    await page.waitForTimeout(1000);
    await shot(page, "territory-" + width);
    if (width === 390) {
      await page.locator(".mobileToggle").click();
      await expect(page.locator(".marker").first()).toBeVisible();
      await page.waitForTimeout(1000);
      await shot(page, "mobile-map");
    }
    for (const section of [
      "Accounts",
      "Verification",
      "Strategy",
      "Saved Lists",
    ]) {
      await nav(page, section);
      await expect(
        page
          .locator(
            section === "Strategy"
              ? ".rankrow"
              : section === "Saved Lists"
                ? ".savedhome"
                : "tbody tr",
          )
          .first(),
      ).toBeVisible();
      expect(
        await page.evaluate(() => document.documentElement.scrollWidth),
      ).toBeLessThanOrEqual(width);
      await shot(page, section.toLowerCase().replace(" ", "-") + "-" + width);
    }
  });
}

test("list-only fallback, all specialties, exclusions and export", async ({
  page,
}) => {
  await page.route("https://tiles.openfreemap.org/**", (route) =>
    route.abort(),
  );
  await page.goto("/?page=territory");
  await expect(page.getByText("Retry map")).toBeVisible();
  await page.getByLabel("Specialty", { exact: true }).selectOption("all");
  await expect(page.locator(".card")).toHaveCount(119);
  await page.getByText("Filters", { exact: true }).click();
  await page.getByLabel("Population").selectOption("all");
  await page.getByText("Apply filters").click();
  await expect(page.locator(".toolbar")).toContainText("2,467 locations");
  const download = page.waitForEvent("download");
  await page.locator(".export").click();
  expect((await download).suggestedFilename()).toBe("fieldatlas.csv");
  await nav(page, "Accounts");
  await page.getByText("Columns", { exact: true }).click();
  await page.getByLabel("Fit", { exact: true }).check();
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "Fit", exact: true }).click();
  await expect(page).toHaveURL(/direction=asc/);
  await page.locator("tbody input").first().check();
  await page.getByText("Save 1", { exact: true }).click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await page.locator(".namelink").first().click();
  await page.getByRole("button", { name: "Save to list", exact: true }).click();
  await expect(page.getByLabel("List name")).toBeVisible();
});

test("research, compare and review a cached public branch with isolated state", async ({
  page,
}) => {
  await page.goto("/?page=verification&q=2600+Loop");
  await page.locator(".namelink").first().click();
  await page.locator(".deepDive > summary").click();
  await page.getByRole("button", { name: "Research account" }).click();
  const modal = page.getByRole("dialog", { name: "Account research" });
  await modal
    .getByLabel(/Public URLs/)
    .fill(
      "https://www.oadoc.com/houston-heights-orthopaedic-surgery-houston-tx/",
    );
  await modal.getByRole("checkbox").check();
  await shot(page, "research-start");
  await modal.getByText("Queue research").click();
  await expect(modal.locator(".comparison")).toContainText("Suite 100");
  await expect(modal).toContainText("COMPLETED");
  await shot(page, "research-review");
  const evaluate = async (action: string) => {
    await modal.getByLabel("Review decision").selectOption(action);
    if (action === "CORRECT")
      await modal
        .getByLabel(/Proposed correction/)
        .fill("Confirm building entrance before a visit");
    await modal
      .getByLabel("Business notes")
      .fill("Review the published address and confirm signage separately.");
    await modal.getByText("Preview decision").click();
    await expect(modal).toContainText("Review impact");
    if (action === "ACCEPT") {
      await expect(modal).toContainText("Coverage 50% → 80%");
      await modal.evaluate((el) => (el.scrollTop = el.scrollHeight));
      await shot(page, "research-preview");
    }
    await modal.getByText("Confirm decision").click();
    await expect(modal.locator(".eyebrow").last()).toContainText(action);
  };
  await evaluate("FLAG");
  await evaluate("CORRECT");
  await evaluate("ACCEPT");
  await modal.locator(".factList button").nth(1).click();
  await evaluate("REJECT");
  await modal.getByText("Jobs", { exact: true }).click();
  await expect(modal.locator(".jobRow")).toHaveCount(1);
  await shot(page, "research-jobs");
  await page.reload();
  await nav(page, "Research");
  await page.locator(".jobRow").first().click();
  await expect(page.locator(".comparison")).toContainText("ACCEPT");
  await page.setViewportSize({ width: 390, height: 844 });
  await shot(page, "research-mobile");
  await expect(
    page
      .locator(".researchPage")
      .evaluate((e) => e.scrollWidth <= e.clientWidth),
  ).resolves.toBeTruthy();
});

import { writeFileSync, unlinkSync } from "node:fs";
test("integration settings, missing credential and offline discovery review", async ({
  page,
}) => {
  const marker = process.env.FIELDATLAS_BROWSER_MARKER!;
  await page.goto("/?page=accounts");
  await nav(page, "Settings");
  await expect(page.locator(".connection")).toContainText("Not Configured");
  await expect(
    page.getByRole("button", { name: "Test connection" }),
  ).toBeDisabled();
  await shot(page, "integrations-missing");
  await page.setViewportSize({ width: 390, height: 844 });
  await shot(page, "integrations-mobile");
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  await page.setViewportSize({ width: 1440, height: 900 });
  writeFileSync(marker, "offline", { flag: "wx" });
  try {
    await page.reload();
    await expect(page.locator(".connection")).toHaveText("Connected");
    await shot(page, "integrations-fixture");
    await page.getByLabel("Daily credits", { exact: true }).fill("0");
    await page.getByText("Save settings").click();
    await expect(page.getByRole("status")).toContainText("Settings saved");
    const selectSite = async () => {
      await page.goto(
        "/?page=accounts&specialty=gastroenterology&q=10950+Resource",
      );
      await page.locator("tbody input").first().check();
      await page.locator(".bulk").getByText("Research accounts").click();
      await expect(
        page.getByRole("combobox", { name: "Discovery", exact: true }),
      ).toHaveValue("tavily");
    };
    await selectSite();
    await expect(page.getByText(/Maximum exceeds/)).toBeVisible();
    await expect(page.getByText("Start research")).toBeDisabled();
    await shot(page, "discovery-budget");
    await page.goto("/?page=settings");
    await page.getByLabel("Daily credits", { exact: true }).fill("60");
    await page.getByText("Save settings").click();
    await expect(page.getByRole("status")).toContainText("Settings saved");
    await selectSite();
    await expect(page.locator(".estimate")).toContainText("$0.032");
    await page
      .getByRole("combobox", { name: "Research depth" })
      .selectOption("QUICK");
    await expect(page.locator(".estimate")).toContainText("$0.016");
    for (const label of [
      "Business telephone",
      "Appointment channels",
      "Referral workflows",
      "Insurance workflows",
    ])
      await page.getByLabel(label, { exact: true }).uncheck();
    await page.getByLabel(/I authorize/).check();
    await shot(page, "discovery-configuration");
    await page.setViewportSize({ width: 390, height: 844 });
    await shot(page, "discovery-mobile");
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.getByText("Start research").click();
    await expect(page.locator(".progressSummary")).toContainText("1 processed");
    await expect(page.locator(".candidate").first()).toContainText(
      "cls.health",
    );
    await page.locator(".candidate summary").first().click();
    await shot(page, "discovery-source");
    await page.setViewportSize({ width: 390, height: 844 });
    await shot(page, "discovery-source-mobile");
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.locator(".candidate").getByText("Flag source").click();
    await expect(page.locator(".candidate summary")).toContainText("FLAG");
    await page
      .getByLabel("Business notes")
      .fill("Isolated check of the public branch address.");
    await page.getByText("Preview decision").click();
    await expect(page.getByText("Review impact")).toBeVisible();
    await page.getByText("Confirm decision").click();
    await expect(page.locator(".eyebrow").last()).toContainText("ACCEPT");
    await page.reload();
    await page.locator(".namelink").first().click();
    await page.locator(".deepDive > summary").click();
    await expect(page.getByText("Discovery sources")).toBeVisible();
    const brief = page.locator(".intelligence");
    await expect(
      brief.getByRole("heading", { name: "Consolidated findings" }),
    ).toBeVisible();
    await expect(brief.locator("ol li")).toHaveCount(3);
    await brief.locator("summary").first().click();
    await expect(brief.locator(".original a").first()).toHaveAttribute(
      "href",
      /^https:\/\//,
    );
    await shot(page, "consolidated-findings");
    const history = page
      .locator("section")
      .filter({ has: page.getByRole("heading", { name: "Discovery sources" }) })
      .last();
    await history.locator("summary").first().click();
    await history.locator(".candidate summary").first().click();
    await expect(history.getByText(/Human-approved/)).toBeVisible();
    await history.getByText(/Human-approved/).scrollIntoViewIfNeeded();
    await shot(page, "discovery-history");
    await page.goto("/?page=settings");
    await expect(page.getByText(/Paid inference disabled/)).toBeVisible();
    await page.getByRole("button", { name: "Test connection" }).click();
    await expect(page.locator(".connection")).toHaveText("Invalid Credentials");
    await shot(page, "integrations-error");
  } finally {
    unlinkSync(marker);
  }
});

test("market explorer, geographic search, comparison and scoped territory", async ({
  page,
}) => {
  await page.goto("/?page=explorer");
  const chooser = page.getByRole("button", { name: "Choose market" });
  await expect(page.locator(".country > svg path")).toHaveCount(51);
  await expect(page.locator(".rankedMarkets tbody tr").first()).toBeVisible();
  await expect(page.locator(".scoreLine").first()).toBeVisible();
  await shot(page, "market-explorer");
  await page
    .getByRole("button", { name: "Explore Texas", exact: true })
    .click();
  await expect(page.locator(".rankedMarkets .perfTitle")).toContainText(
    "Texas",
  );
  await expect(page.locator(".rankedMarkets tbody tr").first()).toContainText(
    ", TX",
  );
  await chooser.click();
  const input = page.getByRole("searchbox", { name: "Search markets" });
  await input.fill("Seattle");
  const seattle = page
    .locator(".marketResults button")
    .filter({ hasText: "Seattle, WA" })
    .filter({ hasText: "City area" });
  await expect(seattle).toBeVisible();
  await shot(page, "geographic-search");
  await seattle.click();
  await expect(page.locator(".marketFocus h2")).toContainText("Seattle");
  await page
    .getByRole("button", { name: "Save Seattle, WA", exact: true })
    .click();
  await page
    .locator(".marketFocus")
    .getByRole("button", { name: "Compare", exact: true })
    .click();
  await input.fill("Austin TX");
  await page
    .locator(".marketResults button")
    .filter({ hasText: "Austin, TX" })
    .first()
    .click();
  await expect(page.locator(".marketFocus h2")).toHaveCount(2);
  await shot(page, "market-comparison");
  await page
    .getByRole("button", { name: "Open territory Seattle, WA" })
    .click();
  await expect(page.locator(".card").first()).toContainText(", WA");
  if (!(await page.getByText(/No mapped locations in these results/).count())) {
    await expect(page.locator(".marker").first()).toBeVisible();
    await page.waitForTimeout(1600);
  }
  await shot(page, "seattle-territory");
  await page.reload();
  await expect(chooser).toContainText("Seattle");
  await expect(page.locator(".card").first()).toContainText(", WA");
  for (const section of ["Accounts", "Verification", "Strategy"]) {
    await nav(page, section);
    await expect(chooser).toContainText("Seattle");
    await expect(
      page.locator(section === "Strategy" ? ".rankrow" : ".namelink").first(),
    ).toBeVisible();
  }
  await chooser.click();
  await expect(page.getByText("Saved markets", { exact: true })).toBeVisible();
  await expect(
    page.getByText("Recently opened", { exact: true }),
  ).toBeVisible();
  await page.keyboard.press("Escape");
  await nav(page, "Markets");
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.locator(".country > svg path")).toHaveCount(51);
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  await shot(page, "market-mobile");
});

test("expansion allocation, reconciliation and regional preferences", async ({
  page,
}) => {
  await page.goto("/");
  await nav(page, "Expansion Planner");
  await expect(page.locator(".planTable tbody tr")).toHaveCount(7);
  await expect(page.locator(".scopeNote").last()).toContainText(
    "Houston scope",
  );
  await shot(page, "expansion-planner");
  await page.getByText(/Houston scope/).click();
  await expect(page.locator(".difference").first()).toBeVisible();
  await page.getByLabel("New reps").fill("2");
  await page
    .getByRole("combobox", { name: "Strategy" })
    .selectOption("regional");
  await page.getByLabel("Limit to states").fill("TX");
  await expect(page.locator(".planTable tbody tr")).toHaveCount(2);
  await expect(page.locator(".planTable tbody tr").first()).toContainText(
    "In region",
  );
  await page.locator(".planTable tbody button").first().click();
  await expect(page.locator(".card").first()).toBeVisible();
});

test("my day from accounts, persisted selection, simulation and brief", async ({
  page,
}) => {
  await page.goto("/?page=accounts&mapped=true");
  const picks = page.locator("tbody input[type=checkbox]");
  for (let i = 0; i < 6; i++) await picks.nth(i).check();
  await page.getByRole("button", { name: "Add to My Day" }).click();
  await expect(page.locator(".stopSetup")).toHaveCount(6);
  await page.reload();
  await expect(page.locator(".stopSetup")).toHaveCount(6);
  await expect(
    page.getByLabel("Plan type").locator("option[value=confirmed]"),
  ).toBeDisabled();
  await shot(page, "my-day-settings");
  const fs = await import("node:fs");
  if (!fs.existsSync("../data/roads/manifest.json")) return;
  await page.getByRole("button", { name: "Simulate route" }).click();
  await expect(page.getByText("Simulated itinerary")).toBeVisible();
  await expect(page.locator(".dayPin").first()).toBeVisible();
  await expect(page.locator(".visit")).toHaveCount(6);
  await expect(page.locator(".visit a").first()).toHaveAttribute(
    "href",
    /maps\/dir/,
  );
  await page.waitForTimeout(2000);
  await shot(page, "my-day");
  await page.locator(".dayName").first().click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await page.getByText("Edit plan").click();
  await page.getByRole("button", { name: "Clear day" }).click();
  await expect(page.getByText("No stops selected")).toBeVisible();
});

test("founder overview shares the allocation, keeps commercial and readiness data separate", async ({
  page,
}) => {
  const detailed: string[] = [];
  page.on("request", (req) => {
    if (
      /api\/v1\/(accounts|verification|map|research|discovery)/.test(req.url())
    )
      detailed.push(req.url());
  });
  await page.goto("/");
  await expect(page.locator("nav [aria-current]")).toHaveText("Overview");
  await expect(page.locator(".overviewTable tbody tr")).toHaveCount(7);
  const stateRows = await (
    await page.request.get("/api/v1/markets?kind=state&limit=60")
  ).json();
  const eligible = stateRows.items.reduce(
    (sum: number, s: { eligible: number }) => sum + s.eligible,
    0,
  );
  await expect(page.locator(".perfCards dd").last()).toHaveText(
    eligible.toLocaleString("en-US"),
  );
  await expect(page.locator(".perf h1")).toHaveText(
    "Seven markets to open next",
  );
  const top = await page
    .locator(".overviewTable tbody tr")
    .first()
    .locator("td button")
    .last()
    .getAttribute("title");
  const orgs = await page.locator(".perfCards dd").nth(2).innerText();
  await page.getByRole("button", { name: "Adjust plan" }).click();
  await expect(page.locator(".planTable tbody tr")).toHaveCount(7);
  await expect(page.locator(".perfCards dd").last()).toHaveText(orgs);
  await expect(page.locator(".execution")).toContainText("unknown");
  await page.getByLabel("New reps").fill("3");
  await page.getByLabel("Limit to states").fill("TX");
  await expect(page.locator(".planTable tbody tr")).toHaveCount(3);
  await expect(page.locator(".planTable tbody tr").first()).toContainText(
    ", TX",
  );
  expect(detailed).toEqual([]);
  await page.getByLabel("Check market readiness").selectOption({ index: 1 });
  await expect(page.locator(".readyLine")).toContainText("visit ready");
  await nav(page, "Overview");
  await page.reload();
  await expect(page.locator(".overviewTable tbody tr")).toHaveCount(3);
  await page.getByRole("button", { name: "Compare top two" }).click();
  await expect(page.locator(".marketFocus h2")).toHaveCount(2);
  await nav(page, "Expansion Planner");
  await page.getByRole("button", { name: "Reset", exact: true }).click();
  await expect(page.locator(".planTable tbody tr")).toHaveCount(7);
  await nav(page, "Overview");
  await page.getByTitle(top!, { exact: true }).click();
  await expect(page.locator("nav [aria-current]")).toHaveText("My Territory");
  await expect(page.locator(".card").first()).toBeVisible();
});
test("workspace switch restores sales filters and legacy market routes", async ({
  page,
}) => {
  await page.goto("/?page=accounts&specialty=orthopedic&q=BHS&mapped=true");
  await expect(page.locator(".namelink").first()).toBeVisible();
  await page.getByRole("button", { name: "GTM workspace" }).click();
  await expect(page.locator(".overviewTable tbody tr")).toHaveCount(7);
  await page.reload();
  await page.getByRole("button", { name: "Sales workspace" }).click();
  await expect(page.locator(".search input")).toHaveValue("BHS");
  await expect(page).toHaveURL(/mapped=true/);
  await page.goto("/?market=city:5363000");
  await expect(page.locator(".marketFocus h2")).toContainText("Seattle");
  await page.goto("/?page=explorer&planner=1");
  await expect(page.locator(".planControls")).toBeVisible();
  await page.getByTitle("Collapse sidebar").click();
  await page.getByRole("button", { name: "Sales workspace" }).click();
  await expect(page.locator("nav[aria-label=Sales]")).toBeVisible();
});

test("sales priority, filter counts, empty results and all accounts sorting", async ({
  page,
}) => {
  await page.goto("/?page=accounts");
  const totals = page.locator(".readinessTotals");
  await expect(page.locator(".groupRow .status")).toHaveText([
    "Call first",
    "Research required",
    "On hold",
  ]);
  await expect(totals.locator("b")).toHaveText(["0", "4", "28", "3"]);
  await expect(page.locator("thead")).not.toContainText(
    /Confidence|Coverage|Fit/,
  );
  const names = page.locator(".namelink");
  await expect(names.first()).toHaveText("UT Physicians");
  await page.locator(".search input").fill("BHS");
  await expect(names).toHaveCount(5);
  await expect(totals.locator("b")).toHaveText(["0", "0", "4", "1"]);
  await totals.getByText("Visit ready").click();
  await expect(page.locator(".tablewrap")).toContainText(
    "No matching locations",
  );
  await expect(totals.locator("b")).toHaveText(["0", "0", "0", "0"]);
  await totals.getByText("Visit ready").click();
  await expect(names).toHaveCount(5);
  await page.getByRole("button", { name: "All Accounts" }).click();
  await expect(page.locator(".groupRow")).toHaveCount(0);
  await expect(page.locator(".col-name .status").first()).toHaveText("On hold");
  await page.getByRole("button", { name: "Location", exact: true }).click();
  await expect(page).toHaveURL(/sort=address/);
  await page.getByRole("button", { name: "Recommended", exact: true }).click();
  await expect(page.locator(".groupRow .status").first()).toHaveText(
    "Research required",
  );
  await nav(page, "My Territory");
  await expect(totals.locator("b")).toHaveText(["0", "0", "4", "1"]);
  await expect(page.locator(".card")).toHaveCount(5);
  await page.getByRole("button", { name: "All Accounts" }).click();
  await expect(page.locator(".card .status").first()).toHaveText("On hold");
  await page.locator(".search input").fill("NoSuchPracticeAnywhere");
  await expect(page.locator(".cards")).toContainText(
    "No locations match these filters",
  );
});

test("sales drawer gates real branches, supports three roles and falls back to discovery", async ({
  page,
}) => {
  await page.goto("/?page=accounts");
  const drawer = page.locator(".drawer");
  const choose = async (s: string) => {
    await page
      .locator("tr[data-site]")
      .filter({ hasText: s })
      .first()
      .locator(".namelink")
      .click();
    await expect(drawer.locator(".salesBrief")).toBeVisible();
  };
  await choose("Mark Provenzano");
  await expect(drawer.locator(".briefActions a")).toHaveAttribute(
    "href",
    "tel:+17134640077",
  );
  await expect(drawer.locator(".businessLine")).toContainText("(713) 464-0077");
  await expect(drawer.locator(".guard")).toContainText("Call only");
  await expect(drawer.getByText("Add to My Day")).toHaveCount(0);
  await expect(drawer.locator(".deepDive")).not.toHaveAttribute("open");
  const openers = new Set<string>();
  for (const name of ["Front desk", "Practice manager", "Physician owner"]) {
    await drawer.getByRole("tab", { name }).click();
    await expect(drawer.getByRole("tabpanel").locator("li")).toHaveCount(3);
    openers.add(await drawer.locator(".opener").innerText());
    await expect(drawer.locator(".talkGrid")).toContainText(
      "Possible objection",
    );
    await expect(drawer.locator(".followUp")).toContainText("Next step");
  }
  expect(openers.size).toBe(3);
  await page.keyboard.press("Escape");
  await choose("6400 Fannin St Suite 1700");
  await expect(drawer.locator(".briefAngle")).toContainText(
    "General discovery",
  );
  await expect(drawer.locator(".opener")).toContainText("patient requests");
  await page.keyboard.press("Escape");
  for (const [branch, warning] of [
    ["17080 Red Oak", "WellMed"],
    ["6410 Fannin", "Multiple numbers"],
    ["1708 Red Oak", "Verify the branch"],
  ]) {
    await choose(branch);
    await expect(drawer.locator(".guard")).toContainText(warning);
    await expect(drawer.locator('a[href^="tel:"]')).toHaveCount(0);
    await expect(drawer.getByRole("tab")).toHaveCount(0);
    await drawer.locator(".briefActions .primary").click();
    await expect(
      drawer.getByRole("button", { name: "Record verification" }),
    ).toBeVisible();
    await page.keyboard.press("Escape");
  }
});

test("sales topics distinguish all five product areas and unsupported signals", async () => {
  const { topicFor } = await import("../app/Sales");
  expect(
    [
      "appointment",
      "referral",
      "insurance",
      "benefits",
      "authorization",
      "recall",
    ].map((field) => topicFor(field).product),
  ).toEqual([
    "Patient Calls",
    "Referrals",
    "Benefits",
    "Benefits",
    "Prior Authorizations",
    "Bringing Patients Back",
  ]);
  for (const field of [undefined, "telephone", "website"])
    expect(topicFor(field).product).toBe("General discovery");
});

test("Custom CRM setup, nested mapping, isolated preview, sync and disconnect", async ({
  page,
}) => {
  await page.goto("/?page=settings");
  await page.getByRole("button", { name: "Configure Custom CRM" }).click();
  const crm = page.locator(".crm");
  const button = (name: string) =>
    crm.getByRole("button", { name, exact: true });
  await expect(crm.locator(".crmHealth")).toHaveText("Disconnected");
  await expect(button("Store credential")).toBeDisabled();
  await button("Connection").click();
  await expect(button("Sync now")).toBeDisabled();
  await expect(button("Test connection")).toBeDisabled();
  await button("Setup").click();
  await crm.getByLabel("Base URL").fill("https://crm.invalid");
  await crm.getByLabel("Authentication").selectOption("api_key");
  await expect(crm.getByLabel("API key header")).toHaveValue("X-API-Key");
  await crm.getByLabel("Resource path").fill("/fixture");
  await crm.getByLabel("Records array path").fill("result.entries");
  await button("Save configuration").click();
  await button("Store credential").click();
  await page
    .getByRole("dialog")
    .getByLabel("API key")
    .fill("isolated-test-secret");
  await button("Save to Keychain").click();
  await expect(crm.getByLabel("Base URL")).toBeDisabled();
  await button("Field mapping").click();
  await button("Preview response").click();
  await expect(crm.getByRole("status")).toContainText("1 sampled");
  await expect(crm.locator("#crm-paths option")).toHaveCount(1);
  await expect(crm.locator("#crm-paths option")).toHaveAttribute(
    "value",
    "business.id",
  );
  await crm.locator("#crm-external_id").fill("business.id");
  await button("Save configuration").click();
  await expect(crm.getByRole("status")).toContainText("Configuration saved");
  await page.reload();
  await button("Field mapping").click();
  await expect(crm.locator("#crm-external_id")).toHaveValue("business.id");
  await button("Connection").click();
  await expect(button("Sync now")).toBeDisabled();
  await button("Test connection").click();
  await expect(button("Sync now")).toBeEnabled();
  await button("Sync now").click();
  await expect(crm.locator(".crmRun").first()).toContainText("1 updated");
  await button("Sync now").click();
  await expect(crm.locator(".crmRun").first()).toContainText("1 unchanged");
  page.once("dialog", (dialog) => dialog.accept());
  await button("Disconnect").click();
  await expect(crm.locator(".crmHealth")).toHaveText("Disconnected");
  await expect(button("Sync now")).toBeDisabled();
  await expect(crm).not.toContainText("isolated-test-secret");
});

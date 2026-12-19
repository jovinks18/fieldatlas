import { test, expect, Page } from "@playwright/test";
async function shot(page: Page, name: string) {
  await page.mouse.move(0, 0);
  await page.screenshot({
    path: "../outputs/screenshots/" + name + ".png",
    animations: "disabled",
  });
}
async function nav(page: Page, label: string) {
  if (await page.locator(".hamb").isVisible())
    await page.locator(".hamb").click();
  await page.locator("nav").getByTitle(label).click();
}
test("territory selection, clustering and named list lifecycle", async ({
  page,
}) => {
  const start = performance.now();
  await page.goto("/");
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
  await nav(page, "Territory");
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
  await nav(page, "Saved lists");
  await expect(page.locator(".savedhome")).toContainText("2 locations");
  await shot(page, "saved-lists");
  await page.locator(".savedhome button").first().click();
  await page.reload();
  await expect(page.locator("tbody tr")).toHaveCount(2);
  await shot(page, "list-detail");
  await page.getByText("Rename", { exact: true }).click();
  await page.getByLabel("List name").fill("Reviewed locations");
  await page.locator("dialog footer").getByText("Rename").click();
  await expect(page.locator(".listtitle")).toContainText("Reviewed locations");
  await page.locator('td button[aria-label^="Remove"]').first().click();
  await expect(page.locator("tbody tr")).toHaveCount(1);
  await page.getByText("Delete", { exact: true }).click();
  await page.getByRole("button", { name: "Delete list" }).click();
  await expect(page.locator(".savedhome")).toContainText("No lists yet");
});

test("table filters, persisted settings, scoring, strategy and verification preview", async ({
  page,
}) => {
  await page.goto("/?page=accounts");
  await expect(page.locator("tbody tr")).toHaveCount(35);
  await shot(page, "accounts");
  await page.getByText("Organizations", { exact: true }).click();
  await expect(page.locator("tbody tr")).toHaveCount(18);
  await page.getByText("Locations", { exact: true }).click();
  await page.getByText("Columns", { exact: true }).click();
  await page.getByLabel("Confidence", { exact: true }).uncheck();
  await page.keyboard.press("Escape");
  await page.reload();
  await expect(page.locator("tbody tr")).toHaveCount(35);
  await expect(page.locator("th").getByText("Confidence")).toHaveCount(0);
  await page.locator(".search input").fill("BHS");
  await expect(page.locator("tbody tr")).toHaveCount(5);
  await page.getByText("Filters", { exact: true }).click();
  await page.getByLabel("Commercial fit min").fill("90");
  await page.getByLabel("Mapping").selectOption("true");
  await page.getByText("Apply filters").click();
  await expect(page.locator("tbody tr")).toHaveCount(1);
  await page.reload();
  await expect(page.locator("tbody tr")).toHaveCount(1);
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
  await expect(page.locator(".metrics")).toContainText("0.818");
  await page
    .getByLabel("Specialty", { exact: true })
    .selectOption("cardiology");
  await expect(page.locator(".metrics")).toContainText("0.538");
  await page
    .getByLabel("Specialty", { exact: true })
    .selectOption("orthopedic");
  await nav(page, "Verification");
  await expect(page.locator("tbody tr")).toHaveCount(28);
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
  await expect(page.locator("tbody tr")).toHaveCount(3);
  await page.locator(".namelink").first().click();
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
    await page.goto("/");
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
      "Saved lists",
    ]) {
      await nav(page, section);
      await expect(
        page
          .locator(
            section === "Strategy"
              ? ".rankrow"
              : section === "Saved lists"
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
  await page.goto("/");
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
  await page.getByRole("button", { name: "Fit", exact: true }).click();
  await expect(page).toHaveURL(/direction=asc/);
  await page.locator("tbody input").first().check();
  await page.getByText("Save 1", { exact: true }).click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await page.locator(".namelink").first().click();
  await page.getByText("Save to list", { exact: true }).click();
  await expect(page.getByLabel("List name")).toBeVisible();
});

import { test, expect, Page } from "@playwright/test";
import { rmSync, writeFileSync } from "node:fs";
// The model and the web are simulated here. See tests/agent_fixture.py.
const state = process.env.FIELDATLAS_BROWSER_STATE!;
const files = [".env", ".agent", ".connected"].map((x) => state + x);
const city = "/?page=territory&specialty=all&market=city:4865000";
async function shot(page: Page, name: string) {
  await page.mouse.move(0, 0);
  await page.screenshot({
    path: "../outputs/screenshots/" + name + ".png",
    animations: "disabled",
  });
}
test.afterEach(() => files.forEach((f) => rmSync(f, { force: true })));
test("the practice agent explains setup, shows its steps and saves approved picks", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto(city);
  await page.getByRole("button", { name: "Find practices" }).click();
  await expect(page.locator(".agentNote")).toContainText("GEMINI_API_KEY");
  await expect(
    page.locator(".agentAsk").getByRole("button", { name: "Find practices" }),
  ).toBeDisabled();
  writeFileSync(files[0], "GEMINI_API_KEY=simulated\n");
  writeFileSync(files[1], "");
  writeFileSync(files[2], "");
  await page.reload();
  await page
    .getByLabel("What to find")
    .fill("Find me 15 practices to visit in San Antonio");
  await page
    .locator(".agentAsk")
    .getByRole("button", { name: "Find practices" })
    .click();
  await expect(page.locator(".agentSteps")).toContainText("Checking who owns");
  await shot(page, "agent-steps");
  await expect(page.locator(".pick")).toHaveCount(15);
  await expect(page.locator(".pick input:checked")).toHaveCount(15);
  await expect(page.locator(".pick").first()).toContainText("Source");
  await page.getByRole("button", { name: "Show on map" }).click();
  await expect(page.locator(".mapcount")).toContainText("15 mapped");
  await expect(page.locator(".pick input:checked")).toHaveCount(15);
  await expect(page.locator(".marker").first()).toBeVisible();
  await page.waitForTimeout(2500);
  await shot(page, "agent-picks");
  await page.locator("summary", { hasText: "Skipped" }).click();
  await expect(page.locator(".agentOthers[open]")).toContainText(
    "Owned by a hospital",
  );
  await page.locator(".agentOthers[open]").scrollIntoViewIfNeeded();
  await shot(page, "agent-skipped");
  await page.locator(".pick input").nth(1).uncheck();
  await page.getByLabel("List name").fill("San Antonio visits");
  await page.getByRole("button", { name: "Approve 14" }).click();
  await expect(page.locator(".agentApprove")).toContainText("Saved");
  await page.getByRole("button", { name: "Open list" }).click();
  await expect(page.locator(".listtitle")).toContainText("San Antonio visits");
  await expect(page.locator("tbody input[type=checkbox]")).toHaveCount(14);
  // Reload keeps the finished run, and a pick opens like any other account.
  await page.goto(city + "&agent=1");
  await expect(page.locator(".pick")).toHaveCount(15);
  await page.locator(".pick .cardtext > button").first().click();
  await expect(page.locator(".drawer")).toBeVisible();
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "Add to My Day" }).click();
  await expect(page.locator(".topbar h2")).toHaveText("My Day");
  expect(errors).toEqual([]);
});
test("a run can be stopped, and the panel closes back to the list", async ({
  page,
}) => {
  writeFileSync(files[0], "GEMINI_API_KEY=simulated\n");
  writeFileSync(files[1], "");
  writeFileSync(files[2], "");
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(city + "&agent=1");
  await page
    .locator(".agentAsk")
    .getByRole("button", { name: /Find practices|Search again/ })
    .click();
  await page
    .locator(".agentSteps")
    .getByRole("button", { name: "Stop" })
    .click();
  await expect(page.locator(".agentSteps")).toContainText("Stopped");
  await shot(page, "agent-mobile");
  await page.getByLabel("Close Find practices").click();
  await expect(page.locator(".card").first()).toBeVisible();
});

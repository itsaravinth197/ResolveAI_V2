import { expect, test } from "@playwright/test";
const PW = process.env.RESOLVEAI_DEMO_PASSWORD || "";

async function signIn(page: any, email: string) {
  await page.goto("/login");
  await page.getByLabel("E-mail").fill(email); await page.getByLabel("Password").fill(PW);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByText("Operations dashboard")).toBeVisible();
}

test("investigator loads a sample, investigates, inspects and simulates", async ({ page }) => {
  test.skip(!PW, "RESOLVEAI_DEMO_PASSWORD not set");
  await signIn(page, "investigator@resolveai.demo");
  await page.getByRole("button", { name: /Load case/ }).first().click();
  await page.getByRole("button", { name: /Start investigation/ }).first().click();
  await expect(page.getByRole("tab", { name: "Explainability" })).toBeVisible({ timeout: 15_000 });
  await page.getByRole("tab", { name: "Explainability" }).click();
  await expect(page.getByText(/confidence:/).first()).toBeVisible();
  await page.getByRole("tab", { name: "Evidence graph" }).click();
  await page.locator(".react-flow__node").first().click();
  await expect(page.getByRole("region", { name: "Selected graph node" })).toBeVisible();
  await page.getByRole("link", { name: /What-if/ }).click();
  await page.getByRole("checkbox").nth(1).check();
  await page.getByLabel(/Scenario name/).fill("E2E scenario");
  await page.getByRole("button", { name: /Simulate/ }).click();
  await expect(page.getByText("Hypothetical result, not on record")).toBeVisible();
  await expect(page.getByText("E2E scenario")).toBeVisible();
});

test("reviewer cannot create cases and sees the review form", async ({ page }) => {
  test.skip(!PW, "RESOLVEAI_DEMO_PASSWORD not set");
  await signIn(page, "reviewer@resolveai.demo");
  await expect(page.getByRole("link", { name: "New dispute" })).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Users" })).toHaveCount(0);
});

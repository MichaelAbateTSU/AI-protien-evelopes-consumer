import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

const OPERATOR_KEY = process.env.ADMIN_API_KEY ?? "local-operator-key";

async function accessible(page: Page) {
  const { violations } = await new AxeBuilder({ page }).analyze();
  expect(violations.map((v) => `${v.id}: ${v.nodes[0]?.html}`)).toEqual([]);
}

async function complete(page: Page, budget: string) {
  await page.goto("/assessment");
  await page.getByLabel("Oily", { exact: true }).check();
  await page.getByLabel("Feeling less greasy").check();
  await page.getByLabel("It is confusing").check();
  await page.getByRole("button", { name: "Continue" }).click();

  await expect(page.getByRole("heading", { name: "What you like" })).toBeFocused();
  await page.getByLabel("Light, like a gel").check();
  await page.getByLabel("Yes, fragrance-free only").check();
  await page.getByLabel("Silk", { exact: true }).check();
  await page.getByLabel("Search for a specific ingredient").fill("vitamin b3");
  await page.getByRole("button", { name: "Avoid Niacinamide" }).click();
  await accessible(page);
  await page.getByRole("button", { name: "Continue" }).click();

  await page.getByLabel("Both", { exact: true }).check();
  await page.getByLabel("I do not shave").check();
  await page.getByLabel("Up to three").check();
  await page.getByRole("button", { name: "Continue" }).click();

  await page.getByLabel("18 to 24").check();
  await page.getByLabel(/most you want to spend/).fill(budget);
  await page.getByLabel(/I am 18 or older/).check();
  await page.getByRole("button", { name: "See my routine" }).click();
  await page.waitForURL("/results");
}

test("a customer gets a routine that respects their limits, rates it and deletes it", async ({ page }) => {
  await page.goto("/?ref=test-shop");
  await accessible(page);
  await complete(page, "60");

  await expect(page.getByRole("heading", { name: "Your routine" })).toBeVisible();
  const products = page.getByRole("region", { name: "Products" });
  await expect(products.getByRole("listitem").first()).toBeVisible();
  await expect(products).not.toContainText("Fibroin");
  await expect(products).not.toContainText("Niacinamide");
  await expect(products).not.toContainText("Parfum");
  await expect(page.getByText("products, brands and prices are fictional")).toBeVisible();
  await expect(page.getByRole("link", { name: /paid link/ }).first()).toHaveAttribute("rel", /sponsored/);
  await accessible(page);

  await page.reload();
  await page.getByLabel("What are you rating?").selectOption({ index: 1 });
  await page.getByLabel("4", { exact: true }).check();
  await page.getByRole("button", { name: "Send rating" }).click();
  await expect(page.getByText(/Your rating is saved/)).toBeVisible();

  // Retaking the assessment must not strand the first routine on the server.
  await complete(page, "40");
  await expect(page.getByText("You have 2 routines in this browser")).toBeVisible();
  for (let remaining = 2; remaining > 0; remaining--) {
    await page.getByRole("button", { name: "Delete" }).click();
    const deleted = page.waitForResponse((r) => r.request().method() === "DELETE");
    await page.getByRole("button", { name: /delete it permanently/ }).click();
    expect((await deleted).status()).toBe(204);
  }
  await expect(page.getByRole("heading", { name: "No routine here yet" })).toBeVisible();
});

test("an impossible budget gets an honest answer", async ({ page }) => {
  await complete(page, "5");
  await expect(page.getByRole("heading", { name: "We found nothing that fits" })).toBeVisible();
  await expect(page.getByText(/cost more than your budget/)).toHaveCount(1);
});

test("a reaction report reaches the operator, who can close it", async ({ page }) => {
  const description = `Redness ${Date.now()}`;
  await page.goto("/report-reaction");
  await page.getByLabel(/Which product/).fill(description);
  await page.getByLabel(/This was serious/).check();
  await accessible(page);
  await page.getByRole("button", { name: "Send to a person" }).click();
  await expect(page.getByText("A person will review your report")).toBeVisible();

  await page.goto("/admin");
  await page.getByLabel("Operator key").fill("wrong");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByText("That key is not right")).toBeVisible();
  await page.getByLabel("Operator key").fill(OPERATOR_KEY);
  await page.getByRole("button", { name: "Sign in" }).click();

  await page.getByRole("button", { name: "Safety" }).click();
  const report = page.getByRole("article").filter({ hasText: description });
  await report.getByLabel("Your name").fill("Pat");
  await report.getByLabel("Status").selectOption("closed");
  await report.getByLabel(/Outcome/).fill("Contacted the customer");
  await report.getByRole("button", { name: "Save review" }).click();
  await expect(report).toContainText("Closed");
});

test("every admin section loads", async ({ page }) => {
  await page.goto("/admin");
  await page.getByLabel("Operator key").fill(OPERATOR_KEY);
  await page.getByRole("button", { name: "Sign in" }).click();
  const tabs = page.getByRole("navigation", { name: "Admin sections" }).getByRole("button");
  await expect(tabs).toHaveCount(12);
  for (const tab of await tabs.all()) {
    await tab.click();
    await page.waitForLoadState("networkidle");
    await expect(page.locator("main").getByRole("alert")).toHaveCount(0);
    await accessible(page);
  }
  await page.getByRole("button", { name: "Calculate" }).click();
  await expect(page.getByRole("row", { name: /before acquisition/ })).toContainText("$25.49");
});

test("content pages are accessible", async ({ page }) => {
  for (const path of ["/how-it-works", "/learn", "/learn/what-is-encapsulation", "/privacy", "/terms", "/account"]) {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await accessible(page);
  }
});

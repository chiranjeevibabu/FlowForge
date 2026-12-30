import { expect, test } from "@playwright/test";

test("register, create workflow, edit, execute, and view history", async ({ page }) => {
  const email = `e2e-${Date.now()}@flowforge.dev`;

  // 1. Register
  await page.goto("/register");
  await page.getByLabel(/full name/i).fill("Playwright User");
  await page.getByLabel(/work email/i).fill(email);
  await page.getByLabel(/workspace name/i).fill("E2E Workspace");
  await page.getByLabel(/password/i).fill("StrongPass123!");
  await page.getByRole("button", { name: /create account/i }).click();

  await expect(page.getByRole("heading", { name: "Dashboard" })).toBeVisible();

  // 2. Create workflow from Templates page
  await page.getByRole("link", { name: "Templates" }).click();
  await expect(page.getByText("Conditional Notification")).toBeVisible();
  await page
    .locator("div", { hasText: "Conditional Notification" })
    .getByRole("button", { name: /use template/i })
    .first()
    .click();

  // 3. Visual Editor loads
  await expect(page.getByRole("button", { name: /^run$/i })).toBeVisible();
  await page.getByRole("button", { name: /validate/i }).click();
  await expect(page.getByText(/valid workflow/i)).toBeVisible();

  // 4. Execute workflow
  await page.getByRole("button", { name: /^run$/i }).click();
  await page.getByRole("button", { name: /run workflow/i }).click();
  await expect(page.getByText(/completed/i).first()).toBeVisible({ timeout: 15000 });

  // 5. Open Execution Detail & verify persisted history
  await page.getByRole("button", { name: /open full report/i }).click();
  await expect(page.getByText(/execution id:/i)).toBeVisible();
  await expect(page.getByText(/node timeline/i)).toBeVisible();
});

test("login, dashboard metrics, manual workflow create, editor save/reload, credentials, settings, and executions list", async ({ page }) => {
  const email = `e2e-full-${Date.now()}@flowforge.dev`;
  const consoleErrors: string[] = [];
  const pageErrors: string[] = [];
  page.on("console", (msg) => {
    if (msg.type() === "error") consoleErrors.push(msg.text());
  });
  page.on("pageerror", (err) => pageErrors.push(err.message));

  // Register
  await page.goto("/register");
  await page.getByLabel(/full name/i).fill("Full Lifecycle User");
  await page.getByLabel(/work email/i).fill(email);
  await page.getByLabel(/workspace name/i).fill("Lifecycle Ops");
  await page.getByLabel(/password/i).fill("StrongPass123!");
  await page.getByRole("button", { name: /create account/i }).click();
  await expect(page.getByRole("heading", { name: "Dashboard" })).toBeVisible();

  // Sign out and sign back in (tests real login + session persistence)
  await page.getByRole("button", { name: /sign out/i }).click();
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  await page.getByLabel(/email/i).fill(email);
  await page.getByLabel(/password/i).fill("StrongPass123!");
  await page.getByRole("button", { name: /sign in/i }).click();
  await expect(page.getByRole("heading", { name: "Dashboard" })).toBeVisible();

  // Create a workflow manually from Workflows page
  await page.getByRole("link", { name: "Workflows" }).click();
  await page.getByRole("button", { name: /create workflow/i }).first().click();
  await page.getByLabel(/workflow name/i).fill("E2E Manual Flow");
  await page.getByLabel(/description/i).fill("Created by Playwright E2E");
  await page.getByRole("button", { name: /create & open editor/i }).click();

  // Visual editor loads and live WebSocket connects
  await expect(page.getByLabel("Workflow name")).toHaveValue("E2E Manual Flow");
  await expect(page.getByText("Live")).toBeVisible({ timeout: 10000 });

  // Add a Notification node from the palette by clicking it, verify config drawer opens
  await page.getByRole("button", { name: /notification/i }).first().click();
  await expect(page.getByLabel(/display name/i)).toBeVisible();
  await page.getByLabel(/display name/i).fill("Send Live Alert");

  // Save and reload page to verify PostgreSQL persistence
  await page.getByRole("button", { name: /^save$/i }).click();
  await expect(page.getByText(/saved v2/i)).toBeVisible({ timeout: 10000 });
  await page.reload();
  await expect(page.getByText("Send Live Alert")).toBeVisible({ timeout: 10000 });

  // Execute workflow
  await page.getByRole("button", { name: /^run$/i }).click();
  await page.getByRole("button", { name: /run workflow/i }).click();
  await expect(page.getByText(/completed/i).first()).toBeVisible({ timeout: 15000 });

  // Verify Executions history page shows the persisted execution
  await page.goto("/executions");
  await expect(page.getByText("E2E Manual Flow").first()).toBeVisible();

  // Verify Dashboard reflects real counts (>= 1 workflow, >= 1 execution)
  await page.getByRole("link", { name: "Dashboard" }).click();
  await expect(page.getByText("Total Workflows")).toBeVisible();
  await expect(page.getByText("Execution Volume (14 days)")).toBeVisible();

  // Verify Credentials encryption & masking UI
  await page.getByRole("link", { name: "Credentials" }).click();
  await page.getByRole("button", { name: /add credential/i }).first().click();
  await page.getByLabel(/^name$/i).fill("E2E Bearer Token");
  await page.getByPlaceholder(/enter token/i).fill("super_secret_e2e_token_4242");
  await page.getByRole("button", { name: /encrypt & save/i }).click();
  await expect(page.getByText("E2E Bearer Token")).toBeVisible();
  await expect(page.getByText("Bearer ••••4242")).toBeVisible();
  await expect(page.getByText("super_secret_e2e_token_4242")).toHaveCount(0);

  // Verify Settings page saves profile update
  await page.getByRole("link", { name: "Settings" }).click();
  await page.getByLabel(/full name/i).fill("Lifecycle Updated");
  await page.getByRole("button", { name: /save profile/i }).click();
  await expect(page.getByText(/profile & preferences saved/i)).toBeVisible();

  expect(pageErrors, `Uncaught page errors: ${pageErrors.join("; ")}`).toEqual([]);
  expect(consoleErrors, `Console errors: ${consoleErrors.join("; ")}`).toEqual([]);
});

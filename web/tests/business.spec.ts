import { test, expect } from "@playwright/test";
import path from "node:path";
test("new tenant, file preview, business forecasts, calendar, exports and isolation", async ({
  page: p,
}) => {
  test.skip(!process.env.ADMIN_PASSWORD, "requires disposable stack");
  test.setTimeout(150000);
  const errors: string[] = [];
  p.on("pageerror", (e) => errors.push(e.message));
  const btn = (name: string) =>
    p.getByRole("button", { name, exact: true }).first();
  const sign = async (name: string) => {
    await btn("Sign in").click();
    const modal = p.getByRole("dialog");
    await modal.getByLabel("Username").fill(name);
    await modal.getByLabel("Password").fill(process.env.ADMIN_PASSWORD!);
    await modal.getByRole("button", { name: "Sign in" }).click();
    await expect(modal).toBeHidden();
  };
  await p.goto("/");
  await sign("admin");
  await btn("Business data").click();
  await p
    .getByLabel("Sales file")
    .setInputFiles(path.resolve("public/sales-template.xlsx"));
  await p.getByLabel("Destination").selectOption("new");
  await p.getByLabel("Company name").fill("Highland QA");
  const user = "qa" + Date.now();
  await p.getByLabel("New administrator username").fill(user);
  await p
    .getByLabel("New administrator password")
    .fill(process.env.ADMIN_PASSWORD!);
  await p.getByRole("checkbox").check();
  await btn("Create company").click();
  await expect(p.getByText(/Company created/)).toBeVisible({ timeout: 30000 });
  await btn("admin").click();
  await btn("Sign out of workspace").click();
  await sign(user);
  await expect(p.locator(".businessBanner")).toContainText("Highland QA");
  await expect(p.locator("body")).not.toContainText("Colombo");
  await btn("Demand forecast").click();
  await btn("Run inference").click();
  await expect(p.getByText(/API inference/)).toBeVisible();
  await btn("Business data").click();
  const received = p.waitForEvent("download");
  await btn("Excel").click();
  expect((await received).suggestedFilename()).toContain("2026-02-25");
  await btn("Daily sales").click();
  await p.getByLabel("Sold TEA01 North").fill("3");
  await p.getByLabel("Sold TEA01 South").fill("5");
  p.once("dialog", (d) => d.accept());
  await btn("Close day and retrain").click();
  await expect(p.getByText(/Highland QA · 2026-02-26/)).toBeVisible();
  await btn("Products").click();
  await expect(p.getByText(/Tea · TEA01/).first()).toBeVisible();
  await btn("Model lab").click();
  await expect(p.getByText("Model error drift")).toBeVisible();
  await expect(p.getByText("1 / 28")).toBeVisible();
  await p.reload();
  await expect(p.locator(".businessBanner")).toContainText("Highland QA");
  await btn("Business data").click();
  await btn("Import").click();
  await p
    .getByLabel("Sales file")
    .setInputFiles(path.resolve("public/sales-template.csv"));
  await p.getByLabel("Type Highland QA to confirm").fill("Highland QA");
  await p.getByRole("checkbox").check();
  await btn("Activate dataset").click();
  await expect(p.locator(".businessBanner")).toContainText("2026-02-25", {
    timeout: 30000,
  });
  await expect(p.locator("body")).not.toContainText("Colombo");
  expect(errors).toEqual([]);
});

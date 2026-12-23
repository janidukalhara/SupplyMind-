import { test, expect, Page } from "@playwright/test";
import {
  simulate,
  defaults,
  seed,
  initial,
  localPlan,
  planInput,
  sandbox,
} from "../lib/planning";
function btn(p: Page, name: string) {
  return p.getByRole("button", { name, exact: true });
}
test("FEFO, stock conservation, donor and pack constraints", () => {
  for (const b of seed.items) {
    const a = simulate(b, initial);
    expect(a.qty).toEqual(
      a.days[6].onHand +
        a.waste +
        a.days.reduce((total, x) => total + x.want - x.missed, 0),
    );
    expect(a.order % b.pack).toBe(0);
    const req = planInput(b, initial, defaults),
      plan = localPlan(req);
    expect(plan.cost).toBeLessThanOrEqual(req.budget);
    for (const x of plan.shipments) {
      expect(x.qty % b.pack).toBe(0);
      expect(x.qty).toBeLessThanOrEqual(
        req.routes.find((r) => r.item === x.item)!.surplus,
      );
    }
  }
  const move = sandbox(initial, {
    op: "transfer",
    id: 1,
    destination: 13,
    qty: 3,
  });
  expect(simulate(seed.items[12], move).days[0].receipts).toBe(3);
  expect(() =>
    sandbox(initial, { op: "adjust", id: 1, qty: 500, out: true }),
  ).toThrow();
});
test("draft, approve, dispatch, receive and retain a demo order", async ({
  page: p,
}) => {
  await p.goto("/");
  await btn(p, "Orders").click();
  await btn(p, "Create order").click();
  await btn(p, "Save draft").click();
  await btn(p, "Approve").click();
  await btn(p, "Mark sent").click();
  await btn(p, "Receive").click();
  await btn(p, "Save changes").click();
  await expect(p.getByText("Closed", { exact: true })).toBeVisible();
  await p.reload();
  await btn(p, "Orders").click();
  await expect(p.getByText("Closed", { exact: true })).toBeVisible();
});
test("forecast detail, stock change, simulation, warehouse and alerts", async ({
  page: p,
}) => {
  const errors: string[] = [];
  p.on("pageerror", (e) => errors.push(e.message));
  await p.goto("/");
  await btn(p, "Demand forecast").click();
  await p.getByLabel("Horizon").selectOption("2");
  await expect(p.getByText("Model drivers")).toBeVisible();
  await btn(p, "Inventory").click();
  await btn(p, "Inspect").first().click();
  await btn(p, "Record movement").click();
  await p.getByLabel("Reason").fill("Audit sample");
  await btn(p, "Save changes").click();
  await expect(p.getByText(/Audit sample/)).toBeVisible();
  await btn(p, "Simulation lab").click();
  await btn(p, "Optimise").click();
  await expect(p.getByText("Local search", { exact: true })).toBeVisible();
  await btn(p, "Save").click();
  await p.getByLabel("Scenario name").fill("Festival");
  await btn(p, "Save changes").click();
  await expect(p.locator(".rowline").filter({hasText:"Festival"})).toBeVisible();
  await btn(p, "Warehouse 3D").click();
  await p.locator(".racks button").nth(4).click();
  await expect(p.getByText(/units · Rack 5$/)).toBeVisible();
  await btn(p, "Alerts").click();
  await btn(p, "Acknowledge").first().click();
  await expect(p.getByText("Acknowledged")).toBeVisible();
  await btn(p, "Suppliers").click();
  await btn(p, "Edit").first().click();
  await p.getByLabel("Name", { exact: true }).fill("North Supply");
  await btn(p, "Save changes").click();
  await expect(p.getByText("North Supply")).toBeVisible();
  await btn(p, "Model lab").click();
  await expect(p.getByText("33.51%")).toBeVisible();
  expect(errors).toEqual([]);
});
test("mobile location switch and keyboard search", async ({ page: p }) => {
  await p.setViewportSize({ width: 390, height: 844 });
  await p.goto("/");
  await p.getByLabel("Location").selectOption("3");
  await btn(p, "Open menu").click();
  await btn(p, "Inventory").click();
  await p.keyboard.press("Control+k");
  await p.getByLabel("Search workspace").fill("spinach");
  await p
    .getByRole("dialog")
    .getByRole("button", { name: /Baby spinach/ })
    .click();
  await expect(p.getByLabel("Product", { exact: true })).toHaveValue("8");
  expect(
    await p.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
});
test("authenticated Spring session with live AI and CP-SAT", async ({
  page: p,
}) => {
  test.skip(!process.env.ADMIN_PASSWORD, "Requires a test backend");
  await p.goto("/");
  await btn(p, "Sign in").first().click();
  await p.getByLabel("Username").fill("admin");
  await p.getByLabel("Password").fill(process.env.ADMIN_PASSWORD!);
  await p.getByRole("dialog").getByRole("button", { name: "Sign in" }).click();
  await expect(p.getByText("Connected workspace")).toBeVisible();
  await btn(p, "Demand forecast").click();
  await btn(p, "Run inference").click();
  await expect(p.getByText(/API inference/)).toBeVisible();
  await btn(p, "Simulation lab").click();
  await btn(p, "Optimise").click();
  await expect(p.getByText("OPTIMAL", { exact: true })).toBeVisible();
  await btn(p, "Administration").click();
  await expect(p.getByText("Team access")).toBeVisible();
});

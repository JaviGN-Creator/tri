import { test } from "node:test";
import assert from "node:assert/strict";
import { normaliseAmazon, asinSummary, totals, delta } from "../js/data/amazon.js";

const day = (d) => `2026-11-${String(d).padStart(2, "0")}T00:00:00+00:00`;
const raw = {
  daily: [
    ...[22, 23, 24, 25, 26, 27, 28].map((d) => ({ account: "spain", asin: "B1", day: day(d), ordered_revenue: 10, ordered_units: 1, glance_views: 10, net_ppm: 0.2, sellable_on_hand_units: d })),
    ...[15, 16, 17, 18, 19, 20, 21].map((d) => ({ account: "spain", asin: "B1", day: day(d), ordered_revenue: 5, ordered_units: 1, glance_views: 10 })),
    { account: "es", asin: "B2", day: day(28), ordered_revenue: 100, ordered_units: 2, glance_views: null },
  ],
  items: [{ asin: "B1", model: "Tapo C200", brand: "Tapo", mapping_method: "wtb_link", sales_rank: 12 }],
  access: [{ account: "spain", report_key: "traffic", status: "DONE" }],
};

test("summary per ASIN over the last 7 days vs previous 7", () => {
  const az = normaliseAmazon(raw);
  assert.deepEqual(az.accounts, ["es", "spain"]);
  const { rows } = asinSummary(az, { days: 7 });
  assert.equal(rows[0].asin, "B2");
  const b1 = rows.find((r) => r.asin === "B1");
  assert.equal(b1.revenue, 70); assert.equal(b1.prevRevenue, 35); assert.equal(b1.onHand, 28);
  assert.equal(b1.conversion, 0.1); assert.equal(b1.model, "Tapo C200");
  assert.equal(rows.find((r) => r.asin === "B2").mapping, "unmapped");
  const t = totals(rows);
  assert.equal(t.revenue, 170); assert.equal(delta(70, 35), 1);
  assert.equal(asinSummary(az, { days: 7, account: "es" }).rows.length, 1);
});

test("no data", () => {
  assert.equal(normaliseAmazon(null), null);
  assert.deepEqual(asinSummary(normaliseAmazon({}), {}).rows, []);
});

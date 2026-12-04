import { test } from "node:test";
import assert from "node:assert/strict";
import { normalisePages, pageTotals, buyboxOf, contentGaps } from "../js/data/amazonPages.js";

const base = { data_observed_at: "2026-12-04T10:00:00+00:00", last_status: "ok", has_buybox: true, has_aplus: true,
  image_count: 7, bullet_count: 5, has_video: true };
const raw = {
  pages: [
    { ...base, asin: "A1", price: "49.99", sold_by_amazon: true, buybox_seller: "Amazon", rating: 4.6, rating_count: 100,
      rating_histogram: '{"5":80,"4":10,"3":5,"2":2,"1":3}', other_offers_count: 13 },
    { ...base, asin: "A2", price: 927.99, sold_by_amazon: false, buybox_seller: "TP-Link España Oficial", rating: 4.0, rating_count: 300 },
    { ...base, asin: "A3", price: 20, sold_by_amazon: false, buybox_seller: "MegaMobile", has_aplus: false, image_count: 3 },
    { ...base, asin: "A4", has_buybox: false, availability_status: "out_of_stock" },
    { asin: "A5", last_status: "captcha", data_observed_at: null },
  ],
  offers: [{ asin: "A1", position: 1, price: "47.99", seller: "X" }, { asin: "A1", position: 0, price: "49.99", is_buybox: true }],
  reviews: [{ asin: "A1", review_id: "R1", rating: 1, review_date: new Date().toISOString().slice(0, 10) },
            { asin: "A1", review_id: "R2", rating: 5, review_date: "2024-01-01" }],
  history: [{ asin: "A1", observed_at: "2026-12-01T10:00:00+00:00", price: 59.99 },
            { asin: "A1", observed_at: "2026-12-04T10:00:00+00:00", price: 49.99 }],
};

test("Buy Box owner and content gaps", () => {
  assert.equal(buyboxOf(raw.pages[0]), "amazon");
  assert.equal(buyboxOf(raw.pages[1]), "brand");
  assert.equal(buyboxOf(raw.pages[2]), "third_party");
  assert.equal(buyboxOf(raw.pages[3]), "none");
  assert.equal(buyboxOf(raw.pages[4]), "unread");
  assert.deepEqual(contentGaps(raw.pages[2]), ["Sin A+", "3 imágenes"]);
  assert.deepEqual(contentGaps(raw.pages[4]), []);
});

test("normalise joins offers, reviews and history; price change vs previous read", () => {
  const ap = normalisePages(raw);
  const a1 = ap.rows.find((r) => r.asin === "A1");
  assert.equal(a1.price, 49.99);
  assert.deepEqual(a1.offers.map((o) => o.position), [0, 1]);
  assert.equal(a1.offers[1].price, 47.99);
  assert.equal(a1.rating_histogram["5"], 80);
  assert.equal(a1.reviews[0].review_id, "R1");
  assert.ok(Math.abs(a1.priceChange - (49.99 - 59.99) / 59.99) < 1e-9);
  assert.equal(normalisePages({ pages: [] }), null);
});

test("totals count only pages that were read", () => {
  const t = pageTotals(normalisePages(raw).rows);
  assert.equal(t.asins, 5);
  assert.equal(t.read, 4);
  assert.deepEqual([t.amazon, t.brand, t.thirdParty, t.noBuybox, t.outOfStock], [1, 1, 1, 1, 1]);
  assert.equal(t.badRecent, 1);
  assert.ok(Math.abs(t.rating - (4.6 * 100 + 4.0 * 300) / 400) < 1e-9);
});

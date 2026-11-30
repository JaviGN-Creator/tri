// Run: node --test web/tests/
import { test } from "node:test";
import assert from "node:assert/strict";
import { buildCatalogue } from "../js/data/model.js";
import { productScore, retailerScores, priceScore, trustScore, contentScore, referencePrice, titleHasModel } from "../js/data/scoring.js";
import { coverageByRetailer, hasData, reasonOf } from "../js/data/coverage.js";

const variant = (o) => ({ brand: "Tapo", section: "Smart Home", category: "Cámaras", pack_size: 1, wtb_status: "has_links",
  product_id: 1, canonical_product_id: 1, model: "Tapo C230", web_model: "Tapo C230", ...o });
const listing = (id, retailer, o = {}) => ({ listing_id: id, variant_id: 1, retailer, found_on: "both", link_type: "product",
  original_url: `https://x/${id}`, is_official_store: retailer === "Tienda Oficial Tapo", ...o });

const at = (cat, r) => cat.listings.find((l) => l.retailer === r);

function catalogue(observations) {
  return buildCatalogue({
    variants: [variant({ variant_id: 1 })],
    listings: [listing(1, "Tienda Oficial Tapo"), listing(2, "Alcampo"), listing(3, "MediaMarkt"), listing(4, "FNAC")],
    observations,
  });
}

const OBS = [
  { listing_id: 1, last_status: "ok", price: 32.99, regular_price: 34.99, recommended_price: 46.99, availability: "in_stock",
    rating: 4.67, review_count: 12, title: "Tapo C230 - Cámara Wi-Fi", image_count: 9, description_chars: 1279, has_specs: true, has_video: false },
  { listing_id: 2, last_status: "ok", price: 51.7, availability: "out_of_stock", rating: null, review_count: 0,
    title: "Cámara TP-LINK Tapo C230", image_count: 3, description_chars: 200, has_specs: true, has_video: false },
  { listing_id: 3, last_status: "no_source", last_status_detail: "Bloquea el acceso automatizado. Siguiente paso: KAM." },
  { listing_id: 4, last_status: "blocked", last_status_detail: "HTTP 403" },
];

test("price: PVPR is the reference; at or below = 100, 4 points per 1 % above", () => {
  const cat = catalogue(OBS);
  const tapo = at(cat, "Tienda Oficial Tapo"), alcampo = at(cat, "Alcampo");
  assert.deepEqual(referencePrice(tapo.variant), { value: 46.99, basis: "PVPR" });
  assert.equal(priceScore(tapo), 100);
  const pct = (51.7 / 46.99 - 1) * 100;
  assert.ok(Math.abs(priceScore(alcampo) - (100 - pct * 4)) < 1e-9);
  assert.equal(priceScore(at(cat, "MediaMarkt")), null, "no price read = no score");
});

test("price: without PVPR or another retailer there is no reference", () => {
  const cat = catalogue([{ listing_id: 2, last_status: "ok", price: 50, review_count: 0, title: "x", image_count: 1, description_chars: 1 }]);
  assert.equal(priceScore(cat.listings.find((l) => l.retailer === "Alcampo")), null);
});

test("trust: rating and volume, zero reviews = 0, unknown = null", () => {
  const cat = catalogue(OBS);
  const t = trustScore(at(cat, "Tienda Oficial Tapo"));
  const expected = 100 * (0.6 * ((4.67 - 3) / 2) + 0.4 * (Math.log10(13) / Math.log10(101)));
  assert.ok(Math.abs(t - expected) < 1e-9);
  assert.equal(trustScore(at(cat, "Alcampo")), 0);
  assert.equal(trustScore(at(cat, "MediaMarkt")), null);
});

test("content: points per signal", () => {
  const cat = catalogue(OBS);
  assert.equal(contentScore(at(cat, "Tienda Oficial Tapo")), 15 + 25 * (6 / 6) + 20 + 15 + 0 + 15);
  assert.equal(contentScore(at(cat, "Alcampo")), 15 + 25 * (3 / 6) + 10 + 15 + 0 + 0);
  assert.equal(contentScore(at(cat, "FNAC")), null);
  assert.ok(titleHasModel("Deco BE65(Pack de 3) | Wi-Fi 7", "Deco BE65"));
  assert.ok(!titleHasModel("Repetidor RE200", "RE450"));
});

test("product and retailer scores only average pillars with data and count coverage", () => {
  const cat = catalogue(OBS);
  const p = cat.products[0];
  const all = productScore(p, cat.retailers);
  assert.notEqual(all.price, null);
  assert.equal(all.basis, 4);
  const mm = productScore(p, cat.retailers, "MediaMarkt");
  assert.equal(mm.price, null);
  assert.equal(mm.trust, null);
  assert.equal(mm.basis, 1);
  const rows = Object.fromEntries(retailerScores(cat.products, cat.retailers).map((r) => [r.retailer, r]));
  assert.equal(rows["Tienda Oficial Tapo"].withData.trust, 1);
  assert.equal(rows.MediaMarkt.withData.price, 0);
});

test("coverage: data per pillar and why it is missing", () => {
  const cat = catalogue(OBS);
  const rows = Object.fromEntries(coverageByRetailer(cat.listings, cat.retailers).map((r) => [r.retailer, r]));
  assert.equal(rows.Alcampo.price, 1);
  assert.equal(rows.MediaMarkt.price, 0);
  assert.match(rows.MediaMarkt.mainGap, /Bloquea/);
  assert.equal(rows.FNAC.statuses.blocked, 1);
  const noObs = buildCatalogue({ variants: [variant({ variant_id: 1 })], listings: [listing(9, "Worten")] }).listings[0];
  assert.equal(hasData(noObs, "price"), false);
  assert.match(reasonOf(noObs), /no visitada/i);
});

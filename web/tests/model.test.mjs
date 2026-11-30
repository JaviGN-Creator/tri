// Run: node --test web/tests/
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { buildCatalogue, filterProducts, originOf } from "../js/data/model.js";

const snapshot = JSON.parse(readFileSync(new URL("../data/catalogue.json", import.meta.url)));

const v = (o) => ({ brand: "Tapo", section: "Smart Home", category: "Cámara de Vigilancia", pack_size: 1, wtb_status: "has_links", ...o });

test("origin separates official, manual and web-search links", () => {
  assert.equal(originOf("both"), "official");
  assert.equal(originOf("detail"), "official");
  assert.equal(originOf("listing"), "official");
  assert.equal(originOf("manual"), "manual");
  assert.equal(originOf("search"), "search");
});

test("TC retail remodels merge into their Tapo product and are searchable", () => {
  const cat = buildCatalogue({
    variants: [
      v({ variant_id: 1, product_id: 10, canonical_product_id: 10, model: "Tapo C200", web_model: "Tapo C200" }),
      v({ variant_id: 2, product_id: 20, canonical_product_id: 10, model: "Tapo C200", web_model: "TC70", retail_equivalent_of: "Tapo C200" }),
    ],
    listings: [
      { listing_id: 1, variant_id: 1, retailer: "Amazon", found_on: "both", link_type: "product", original_url: "https://www.amazon.es/dp/X" },
      { listing_id: 2, variant_id: 2, retailer: "MediaMarkt", found_on: "search", link_type: "product", original_url: "https://www.mediamarkt.es/x" },
    ],
  });
  assert.equal(cat.products.length, 1);
  const p = cat.products[0];
  assert.deepEqual(p.aliases, ["TC70"]);
  assert.equal(p.variants.length, 2);
  assert.equal(p.variants[1].retailModel, "TC70");
  assert.deepEqual(p.officialRetailers, ["Amazon"]);
  assert.deepEqual(p.otherRetailers, ["MediaMarkt"]);
  assert.equal(filterProducts(cat.products, { q: "tc70" }).length, 1);
  assert.equal(filterProducts(cat.products, { q: "camara c200" }).length, 1, "search ignores accents");
});

test("products without links stay in the catalogue", () => {
  const cat = buildCatalogue({ variants: [v({ variant_id: 1, product_id: 1, canonical_product_id: 1, model: "X", web_model: "X", wtb_status: "no_links" })] });
  assert.equal(cat.products.length, 1);
  assert.equal(cat.products[0].linkStatus, "none");
  assert.equal(filterProducts(cat.products, { links: "none" }).length, 1);
});

test("real snapshot: counts match the export and TC models are merged", () => {
  const cat = buildCatalogue(snapshot);
  assert.equal(cat.variantsCount, snapshot.variants.length);
  assert.equal(cat.listings.length, snapshot.listings.length);
  assert.deepEqual(new Set(cat.brands), new Set(["TP-Link", "Tapo", "Mercusys"]));
  const mapped = readFileSync(new URL("../../config/model_equivalences.csv", import.meta.url), "utf8")
    .split(/\r?\n/).slice(1).filter(Boolean).map((line) => line.split(",")[0].trim());
  assert.ok(mapped.length >= 9);
  for (const alias of mapped) {
    assert.ok(!cat.products.some((p) => p.model.toLowerCase() === alias.toLowerCase()),`${alias} is not its own product`);
  }
  const c200 = cat.products.find((p) => p.model === "Tapo C200");
  assert.ok(c200.aliases.includes("TC70"));
  assert.equal(filterProducts(cat.products, { q: "TC70" })[0], c200);
  const search = cat.listings.filter((l) => l.found_on === "search");
  assert.ok(search.length > 0 && search.every((l) => l.origin === "search"));
});

test("scorecard: presence points, brand-only retailers and partial overall", async () => {
  const { productScore, retailerScores, presenceFor, PRESENCE_POINTS } = await import("../js/data/scoring.js");
  const cat = buildCatalogue({
    variants: [v({ variant_id: 1, product_id: 1, canonical_product_id: 1, model: "Deco X", web_model: "Deco X", brand: "TP-Link" })],
    listings: [
      { listing_id: 1, variant_id: 1, retailer: "Amazon", found_on: "both", link_type: "product", original_url: "https://a" },
      { listing_id: 2, variant_id: 1, retailer: "MediaMarkt", found_on: "search", link_type: "product", original_url: "https://m" },
      { listing_id: 3, variant_id: 1, retailer: "FNAC", found_on: "both", link_type: "search", original_url: "https://f" },
    ],
  });
  const p = cat.products[0];
  const retailers = ["Amazon", "MediaMarkt", "FNAC", "Worten", "Tienda Oficial Tapo"];
  assert.equal(presenceFor(p, "Amazon"), PRESENCE_POINTS.officialProduct);
  assert.equal(presenceFor(p, "MediaMarkt"), PRESENCE_POINTS.unofficialProduct);
  assert.equal(presenceFor(p, "FNAC"), PRESENCE_POINTS.generic);
  assert.equal(presenceFor(p, "Worten"), 0);
  const s = productScore(p, retailers);
  assert.equal(s.presence, (100 + 75 + 30 + 0) / 4, "Tapo store does not count for a TP-Link product");
  assert.equal(s.price, null);
  assert.equal(s.overall, s.presence);
  assert.equal(s.basis, 1);
  const tapo = retailerScores(cat.products, retailers).find((r) => r.retailer === "Tienda Oficial Tapo");
  assert.equal(tapo.products, 0);
  assert.equal(tapo.presence, null);
});

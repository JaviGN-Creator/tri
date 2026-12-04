// Runs inside an Amazon.es product page after the "Otros vendedores" panel (AOD) has opened.
// Returns one entry per offer the panel lists (pinned = the featured / Buy Box offer).
() => {
  const clean = (s) => (s || "").replace(/[‎‏]/g, "").replace(/\s+/g, " ").trim();
  const text = (sel, root) => { const e = root.querySelector(sel); return e ? clean(e.innerText || e.textContent) || null : null; };
  const offers = [];
  let i = 0;
  for (const o of document.querySelectorAll("#aod-pinned-offer, #aod-offer")) {
    const link = o.querySelector("#aod-offer-soldBy a");
    const href = link ? link.getAttribute("href") || "" : "";
    const m = href.match(/[?&]seller=([A-Z0-9]+)/);
    const priceLabel = o.querySelector(".apex-pricetopay-accessibility-label, [id^=aod-price] .a-offscreen, .a-price .a-offscreen");
    const sold = o.querySelector("#aod-offer-soldBy");
    let seller = null;
    if (sold) {
      seller = link ? clean(link.textContent) : null;
      if (!seller) {
        const t = sold.querySelector(".a-col-right .a-size-small, .a-col-right span");
        seller = t ? clean(t.textContent) : clean(sold.textContent).replace(/^Vendedor\s*/i, "");
      }
    }
    offers.push({
      position: i++, pinned: o.id === "aod-pinned-offer",
      price: priceLabel ? clean(priceLabel.textContent) : null,
      condition: text("#aod-offer-heading", o),
      ships_from: (text("#aod-offer-shipsFrom", o) || "").replace(/^Envía\s*(por|desde)?\s*/i, "") || null,
      seller, seller_id: m ? m[1] : null,
      seller_rating: text("#aod-offer-seller-rating", o),
      delivery: text("[id^=mir-layout-DELIVERY_BLOCK-slot-PRIMARY_DELIVERY_MESSAGE]", o),
      fba: /isAmazonFulfilled=1/.test(href) || /Amazon/i.test(text("#aod-offer-shipsFrom", o) || ""),
    });
  }
  return { offers, total_text: text("#aod-filter-offer-count-string, #aod-total-offer-count", document) };
}

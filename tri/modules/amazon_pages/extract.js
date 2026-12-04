// Runs inside an Amazon.es product page (Playwright page.evaluate). Reads only what the page shows to any
// visitor and returns raw strings; tri/modules/amazon_pages/parsers.py turns them into numbers.
// No clicks, no form input: the "all offers" panel is opened separately by the pipeline.
() => {
  const clean = (s) => (s || "").replace(/[‎‏]/g, "").replace(/\s+/g, " ").trim();
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
  // Visible text of an element without inline <script>/<style> (Amazon embeds scripts inside some blocks).
  const txt = (e) => { if (!e) return null; const c = e.cloneNode(true); c.querySelectorAll("script,style,noscript").forEach((x) => x.remove());
    return clean(c.textContent) || null; };
  const text = (sel, root) => txt($(sel, root));
  const firstText = (sels, root) => { for (const s of sels) { const t = text(s, root); if (t) return t; } return null; };
  const html = document.documentElement.innerHTML;

  const out = { url: location.href, page_title: document.title || null };
  out.captcha = !!$("form[action*='validateCaptcha']") || /captcha/i.test(document.title)
    || (/Introduce los caracteres que aparecen|Escriba los caracteres/i.test(html) && !$("#productTitle"));
  out.not_found = !$("#productTitle") && (/Página no encontrada|Page Not Found|buscando algo/i.test(document.title + text("body")?.slice(0, 500)));
  if (out.captcha || out.not_found) return out;

  // ---------- identity ----------
  out.title = text("#productTitle");
  out.byline = text("#bylineInfo");
  out.breadcrumbs = $$("#wayfinding-breadcrumbs_feature_div li a").map((a) => clean(a.textContent)).filter(Boolean);
  out.delivery_location = firstText(["#contextualIngressPtLabel_deliveryShortLine", "#glow-ingress-line2"]);

  // ---------- price (featured offer) ----------
  const core = $("#corePriceDisplay_desktop_feature_div") || $("#corePrice_desktop") || $("#corePrice_feature_div");
  out.price = core ? firstText([".priceToPay .a-offscreen", ".apex-pricetopay-accessibility-label",
    ".a-price.aok-align-center .a-offscreen", ".a-price .a-offscreen"], core) : null;
  if (!out.price) out.price = firstText(["#corePrice_feature_div .a-offscreen", "#price_inside_buybox", "#newBuyBoxPrice"]);
  out.list_price = core ? firstText([".basisPrice .a-offscreen", ".a-text-price[data-a-strike] .a-offscreen",
    ".a-text-price .a-offscreen"], core) : null;
  out.list_price_label = core ? text(".basisPrice", core) : null;
  out.savings = core ? text(".savingsPercentage", core) : null;
  out.unit_price = core ? text(".pricePerUnit", core) : null;

  // ---------- availability & buy box ----------
  out.availability = firstText(["#availability > span", "#availability", "#outOfStock .a-color-price", "#outOfStock"]);
  out.has_add_to_cart = !!$("#add-to-cart-button");
  out.has_buy_now = !!$("#buy-now-button");
  out.see_all_buying_options = !!$("#buybox-see-all-buying-choices") && !$("#add-to-cart-button");
  out.buybox_seller = firstText(["#sellerProfileTriggerId", "#merchantInfoFeature_feature_div .offer-display-feature-text",
    "#merchantInfoFeature_feature_div", "#merchant-info", "#tabular-buybox .tabular-buybox-text[tabular-attribute-name='Vendido por']"]);
  const mid = $("#merchantID"); out.buybox_seller_id = mid ? (mid.value || mid.getAttribute("value")) || null : null;
  out.buybox_ships_from = firstText(["#fulfillerInfoFeature_feature_div .offer-display-feature-text",
    "#fulfillerInfoFeature_feature_div", "#tabular-buybox .tabular-buybox-text[tabular-attribute-name='Enviado desde']"]);
  out.other_offers = firstText(["#aod-ingress-link", "#olpLinkWidget_feature_div .olp-text-box", "#olpLinkWidget_feature_div",
    "#dynamic-aod-ingress-box"]);
  out.coupon = firstText(["#couponBadgeRegularVpc", "#promoPriceBlockMessage_feature_div .couponLabelText",
    "#vpcButton", "#couponsInBuybox_feature_div"]);
  out.promotions = firstText(["#promoPriceBlockMessage_feature_div", "#applicablePromotionList_feature_div"]);
  out.deal_badge = firstText(["#dealBadge_feature_div", "#dealBadgeSupportingText"]);
  out.amazons_choice = !!($("#acBadge_feature_div .ac-badge-wrapper") || $("#acBadge_feature_div .a-badge"));
  out.best_seller_badge = firstText(["#zeitgeistBadge_feature_div .badge-link", "#zeitgeistBadge_feature_div"]);
  out.bought_last_month = text("#social-proofing-faceout-title-tk_bought");

  // ---------- content ----------
  out.bullets = $$("#feature-bullets li span.a-list-item, #feature-bullets li").map(txt)
    .filter((t, i, a) => t && a.indexOf(t) === i && !/^Ver más detalles/i.test(t));
  out.description = text("#productDescription");
  out.has_aplus = !!($("#aplus .aplus-v2") || $("#aplus .aplus-module") || $("#aplus_feature_div .aplus-module")
    || $("#aplus_feature_div .celwidget"));
  out.has_brand_story = !!$("#aplusBrandStory_feature_div .apm-brand-story-carousel, #aplusBrandStory_feature_div .aplus-module");
  out.image_count = $$("#altImages li.imageThumbnail").length || $$("#altImages li.item").length || null;
  out.video_count = $$("#altImages li.videoThumbnail").length;
  out.has_video = out.video_count > 0 || !!$("#videoBlock_feature_div video, #vse-related-videos .vse-video-item");
  const img = $("#landingImage, #imgBlkFront");
  out.main_image = img ? (img.getAttribute("data-old-hires") || img.getAttribute("src")) : null;
  out.has_variations = !!$("#twister .a-button-toggle, #twister li[data-asin], #inline-twister-row-size_name, [id^=inline-twister-row]");

  // ---------- product details (model, rank, first available) ----------
  const details = {};
  for (const li of $$("#detailBullets_feature_div li")) {
    const k = text(".a-text-bold", li); const t = txt(li) || "";
    if (k) details[clean(k).replace(/[:\s]+$/, "")] = clean(t.slice(t.indexOf(k) + k.length).replace(/^[\s:]+/, ""));
  }
  for (const tr of $$("#prodDetails tr, #productDetails_detailBullets_sections1 tr, #productDetails_techSpec_section_1 tr")) {
    const k = text("th", tr), v = text("td", tr); if (k && v) details[k] = v;
  }
  out.details = details;
  out.sales_rank_text = Object.entries(details).find(([k]) => /más vendidos/i.test(k))?.[1]
    || text("#SalesRank") || null;

  // ---------- ratings & reviews ----------
  out.rating = firstText(["#acrPopover .a-icon-alt", "[data-hook=rating-out-of-text]", "#acrPopover"]);
  out.rating_count = firstText(["#acrCustomerReviewText", "[data-hook=total-review-count]"]);
  // aria-label "Un 58 por ciento de las reseñas tienen 5 estrellas" is the most stable form; row text otherwise.
  out.histogram = $$("#histogramTable a[aria-label]").map((a) => a.getAttribute("aria-label"));
  if (!out.histogram.length) out.histogram = $$("#histogramTable li, #histogramTable tr").map(txt).filter(Boolean);
  out.review_summary = text("#product-summary p, [data-hook=cr-insights-widget-summary]");
  const seen = new Set(); out.reviews = [];
  for (const r of $$("#cm-cr-dp-review-list [data-hook=review], #cm-cr-global-review-list [data-hook=review], [data-hook=review]")) {
    const id = (r.id || "").replace(/^.*_/, "") || null;
    if (!id || seen.has(id) || r.closest("[id^=carouselModal]")) continue; seen.add(id);
    const body = $("[data-hook=reviewRichContentContainer]", r) || $("[data-hook=review-body]", r) || $("[data-hook=reviewText]", r);
    out.reviews.push({
      id,
      rating: firstText(["[data-hook=review-star-rating] .a-icon-alt", "[data-hook=cmps-review-star-rating] .a-icon-alt", "[data-hook=review-star-rating]"], r),
      title: firstText(["[data-hook=review-title] span:not(.a-icon-alt):not(.a-letter-space)", "[data-hook=reviewTitle]", "[data-hook=review-title]"], r),
      date: text("[data-hook=review-date]", r),
      verified: !!$("[data-hook=avp-badge], [data-hook=avp-badge-linkless]", r),
      helpful: text("[data-hook=helpful-vote-statement]", r),
      variant: text("[data-hook=format-strip], [data-hook=product-variation-attributes]", r),
      body: body ? (txt(body) || "").slice(0, 2000) : null,
      translated: !!$("[data-hook=translationInfo]", r) && !!text("[data-hook=translationInfo]", r),
    });
  }
  return out;
}

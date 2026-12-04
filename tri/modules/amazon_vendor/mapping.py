"""Link ASINs to the Product Master. Methods, most reliable first:

1. manual        config/amazon_asin_map.csv (asin, model, pack_size, note), filled by the business.
2. wtb_link      the ASIN appears in an official Where to Buy link of a variant.
3. ean           an EAN of the catalog item equals a product EAN.
4. model_number  the Amazon model / part number equals exactly one catalogue model (TC retail remodels
                 resolve to their equivalent via model_equivalences).
Nothing is matched from free-text titles: anything else stays `unmapped` for review.
"""
from __future__ import annotations

import csv
import re
from collections import defaultdict

from sqlalchemy import select

from tri.config import ROOT
from tri.db.models import (ModelEquivalence, Product, ProductVariant, Retailer, RetailerListing)
from tri.modules.amazon_vendor.catalog import pack_from_text

MANUAL_CSV = ROOT / "config" / "amazon_asin_map.csv"
BRAND_WORDS = {"tp", "link", "tplink", "tapo", "mercusys"}


def norm_model(s: str | None) -> str:
    s = (s or "").lower()
    s = re.sub(r"\(.*?\)", " ", s)                                     # "(2-pack)", "(EU)"
    s = re.sub(r"\b(\d+\s*-?\s*pack|pack\s*(de\s*)?\d+)\b", " ", s)
    words = [w for w in re.split(r"[^a-z0-9]+", s) if w and w not in BRAND_WORDS]
    return "".join(words)


def model_keys(model: str) -> set[str]:
    full = norm_model(model)
    keys = {full} if full else set()
    words = [w for w in re.split(r"[^a-z0-9]+", (model or "").lower()) if w and w not in BRAND_WORDS]
    rest = "".join(words[1:])
    if len(words) > 1 and len(rest) >= 3 and re.search(r"\d", rest):     # "Archer AX55" -> also "ax55"
        keys.add(rest)
    return keys


class Mapper:
    def __init__(self, db):
        self.db = db
        products = list(db.scalars(select(Product).where(Product.status == "active")))
        self.products = {p.id: p for p in products}
        self.canon = {p.id: (p.canonical_product_id or p.id) for p in products}
        self.variants = defaultdict(list)
        for v in db.scalars(select(ProductVariant)):
            self.variants[v.product_id].append(v)
        self.by_key: dict[str, set[int]] = defaultdict(set)
        for p in products:
            for k in model_keys(p.model):
                self.by_key[k].add(self.canon[p.id])
        for e in db.scalars(select(ModelEquivalence)):     # aliases not published as their own product
            canon = next((p for p in products if p.model.lower() == e.canonical_model.lower()), None)
            if canon:
                for k in model_keys(e.alias_model):
                    self.by_key[k].add(self.canon[canon.id])
        self.by_ean = defaultdict(set)
        for p in products:
            if p.ean:
                self.by_ean[p.ean.strip()].add(self.canon[p.id])
        self.by_asin = defaultdict(set)
        q = (select(RetailerListing.asin, RetailerListing.variant_id).join(Retailer)
             .where(RetailerListing.asin.is_not(None), RetailerListing.active.is_(True)))
        for asin, vid in db.execute(q):
            self.by_asin[asin.upper()].add(vid)
        self.manual = self._load_manual()

    def _load_manual(self) -> dict[str, dict]:
        if not MANUAL_CSV.exists():
            return {}
        with open(MANUAL_CSV, encoding="utf-8") as f:
            return {r["asin"].strip().upper(): r for r in csv.DictReader(f) if (r.get("asin") or "").strip()}

    def _variant_for(self, product_id: int, pack: int | None) -> int | None:
        vs = self.variants.get(product_id, [])
        if pack and pack > 1:
            m = [v for v in vs if v.pack_size == pack]
            return m[0].id if len(m) == 1 else None
        singles = [v for v in vs if (v.pack_size or 1) == 1]
        return singles[0].id if len(singles) == 1 else (vs[0].id if len(vs) == 1 else None)

    def map(self, asin: str, item: dict | None) -> dict:
        item = item or {}
        asin = asin.upper()
        pack = item.get("package_quantity")
        if not pack or pack == 1:
            pack = pack_from_text(item.get("title"), item.get("model_number")) or pack
        if asin in self.manual:
            r = self.manual[asin]
            ids = self.by_key.get(norm_model(r.get("model")), set())
            if len(ids) == 1:
                pid = next(iter(ids))
                mp = int(r["pack_size"]) if (r.get("pack_size") or "").strip().isdigit() else pack
                return self._result(pid, self._variant_for(pid, mp), "manual", r.get("note") or "config/amazon_asin_map.csv")
            return {"product_id": None, "variant_id": None, "mapping_method": "unmapped",
                    "mapping_note": f"Mapeo manual con modelo desconocido: {r.get('model')!r}"}
        vids = self.by_asin.get(asin)
        if vids:
            vlist = [v for vs in self.variants.values() for v in vs if v.id in vids]
            pids = {self.canon.get(v.product_id, v.product_id) for v in vlist}
            if len(pids) == 1:
                pid = next(iter(pids))
                vid = vlist[0].id if len(vlist) == 1 else None
                return self._result(pid, vid, "wtb_link", "ASIN en un enlace oficial de Dónde comprar")
        for ean in item.get("eans") or []:
            ids = self.by_ean.get(ean)
            if ids and len(ids) == 1:
                pid = next(iter(ids))
                return self._result(pid, self._variant_for(pid, pack), "ean", f"EAN {ean}")
        for fld in ("model_number", "part_number"):
            key = norm_model(item.get(fld))
            ids = self.by_key.get(key) if key else None
            if ids and len(ids) == 1:
                pid = next(iter(ids))
                return self._result(pid, self._variant_for(pid, pack), "model_number",
                                    f"{fld} {item.get(fld)!r}" + (f", pack {pack}" if pack and pack > 1 else ""))
            if ids and len(ids) > 1:
                return {"product_id": None, "variant_id": None, "mapping_method": "unmapped",
                        "mapping_note": f"{fld} {item.get(fld)!r} coincide con varios productos"}
        return {"product_id": None, "variant_id": None, "mapping_method": "unmapped",
                "mapping_note": "Sin enlace oficial, EAN ni modelo coincidente" if item else "Sin datos de catálogo"}

    def _result(self, pid, vid, method, note):
        return {"product_id": pid, "variant_id": vid, "mapping_method": method, "mapping_note": note}

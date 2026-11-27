"""Model equivalences (retail remodels -> canonical product), maintained by the business in
config/model_equivalences.csv and synchronised into the `model_equivalences` table."""
from __future__ import annotations

import csv
import re

from sqlalchemy import func, select

from tri.config import ROOT
from tri.db.models import Brand, ExtractionError, ModelEquivalence, Product, utcnow

CSV_PATH = ROOT / "config" / "model_equivalences.csv"
# Naming patterns of TP-Link retail-exclusive remodels (TC = cameras, TL = lighting).
RETAIL_PATTERN = re.compile(r"^T[CL]\d", re.I)


def sync_from_csv(db) -> int:
    if not CSV_PATH.exists():
        return 0
    n = 0
    with open(CSV_PATH, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            alias, canon = row["alias_model"].strip(), row["canonical_model"].strip()
            if not alias or not canon:
                continue
            e = db.scalars(select(ModelEquivalence).where(func.lower(ModelEquivalence.alias_model) == alias.lower())).first()
            if e is None:
                e = ModelEquivalence(alias_model=alias)
                db.add(e)
            e.canonical_model, e.relation = canon, row.get("relation") or "retail_remodel"
            e.source, e.notes, e.updated_at = row.get("source"), row.get("notes"), utcnow()
            n += 1
    db.commit()
    return n


def apply(db, run_id: int | None = None) -> dict:
    """Link alias products to their canonical product and give them the canonical brand."""
    sync_from_csv(db)
    by_model = {p.model.lower(): p for p in db.scalars(select(Product))}
    linked, missing = 0, []
    eq_aliases = set()
    for e in db.scalars(select(ModelEquivalence)):
        eq_aliases.add(e.alias_model.lower())
        alias, canon = by_model.get(e.alias_model.lower()), by_model.get(e.canonical_model.lower())
        if alias is None:
            continue
        if canon is None:
            missing.append(e.alias_model)
            db.add(ExtractionError(run_id=run_id, stage="equivalence", severity="warning", url=alias.official_url,
                                   product_model=alias.model,
                                   message=f"Canonical model '{e.canonical_model}' not found in the catalogue"))
            continue
        alias.canonical_product_id = canon.id
        alias.brand_id = canon.brand_id
        alias.brand_rule = f"retail_equivalent_of:{canon.model}"
        linked += 1
    # Products that look like retail remodels but have no equivalence yet.
    candidates = []
    tplink = db.scalars(select(Brand).where(Brand.name == "TP-Link")).first()
    for p in by_model.values():
        if (p.model.lower() not in eq_aliases and RETAIL_PATTERN.match(p.model) and p.status == "active"
                and p.main_section == "Smart Home" and (tplink is None or p.brand_id == tplink.id)):
            candidates.append(p.model)
            db.add(ExtractionError(run_id=run_id, stage="equivalence", severity="info", url=p.official_url,
                                   product_model=p.model,
                                   message="Possible retail remodel without equivalence: please provide the "
                                           "equivalent Tapo model (config/model_equivalences.csv)"))
    db.commit()
    return {"equivalences_linked": linked, "canonical_missing": missing, "unmapped_candidates": sorted(candidates)}

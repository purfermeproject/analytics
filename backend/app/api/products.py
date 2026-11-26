"""Product Master: products, marketplace identifiers, bundles, CSV import, relinking."""
from __future__ import annotations

import csv
import io

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, select, union_all
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..auth import CurrentUser, audit, require
from ..db import get_db
from ..ingestion.normalize import parse_number
from ..ingestion.pipeline import relink_products
from ..models import AdPerformance, BundleComponent, InventorySnapshot, Product, ProductIdentifier, SalesPerformance
from ..platforms import IDENTIFIER_TYPES

router = APIRouter(prefix="/api/products", tags=["products"])


class IdentifierIn(BaseModel):
    id_type: str
    value: str = Field(..., min_length=1)


class ComponentIn(BaseModel):
    component_id: int
    quantity: float = 1


class ProductIn(BaseModel):
    internal_sku: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    category: str | None = None
    weight_grams: float | None = None
    pack_size: int | None = None
    mrp: float | None = None
    cogs: float | None = None
    gst_rate: float | None = None
    is_bundle: bool = False
    status: str = "active"
    identifiers: list[IdentifierIn] = Field(default_factory=list)
    components: list[ComponentIn] = Field(default_factory=list)


def _out(p: Product) -> dict:
    return {"id": p.id, "internal_sku": p.internal_sku, "name": p.name, "category": p.category, "weight_grams": p.weight_grams,
            "pack_size": p.pack_size, "mrp": p.mrp, "cogs": p.cogs, "gst_rate": p.gst_rate, "is_bundle": p.is_bundle, "status": p.status,
            "identifiers": [{"id": i.id, "id_type": i.id_type, "value": i.value} for i in p.identifiers],
            "components": [{"component_id": c.component_id, "name": c.component.name if c.component else None, "quantity": c.quantity}
                           for c in p.components],
            "created_at": p.created_at, "updated_at": p.updated_at}


def _apply(db: Session, p: Product, body: ProductIn) -> None:
    for k in ("internal_sku", "name", "category", "weight_grams", "pack_size", "mrp", "cogs", "gst_rate", "is_bundle", "status"):
        setattr(p, k, getattr(body, k))
    for i in body.identifiers:
        if i.id_type not in IDENTIFIER_TYPES:
            raise HTTPException(400, f"Unknown identifier type {i.id_type}")
    p.identifiers = [ProductIdentifier(id_type=i.id_type, value=i.value.strip()) for i in body.identifiers]
    if body.components:
        if any(c.component_id == p.id for c in body.components):
            raise HTTPException(400, "A bundle cannot contain itself")
        p.components = [BundleComponent(component_id=c.component_id, quantity=c.quantity) for c in body.components]
        p.is_bundle = True
    else:
        p.components = []


@router.get("")
def list_products(q: str | None = None, category: str | None = None, db: Session = Depends(get_db),
                  _: CurrentUser = Depends(require("view_products"))):
    stmt = select(Product).order_by(Product.name)
    if q:
        stmt = stmt.where(Product.name.ilike(f"%{q}%") | Product.internal_sku.ilike(f"%{q}%"))
    if category:
        stmt = stmt.where(Product.category == category)
    return {"items": [_out(p) for p in db.scalars(stmt)], "identifier_types": IDENTIFIER_TYPES}


@router.post("")
def create_product(body: ProductIn, request: Request, db: Session = Depends(get_db), user: CurrentUser = Depends(require("manage_products"))):
    p = Product(internal_sku=body.internal_sku, name=body.name)
    db.add(p)
    try:
        db.flush()
        _apply(db, p, body)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Internal SKU or a marketplace identifier is already used by another product") from exc
    linked = relink_products(db)
    audit(db, user, "product_create", "product", str(p.id), {"sku": p.internal_sku}, request)
    return {**_out(p), "relinked_records": linked}


@router.put("/{product_id}")
def update_product(product_id: int, body: ProductIn, request: Request, db: Session = Depends(get_db),
                   user: CurrentUser = Depends(require("manage_products"))):
    p = db.get(Product, product_id)
    if not p:
        raise HTTPException(404, "Product not found")
    try:
        _apply(db, p, body)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Internal SKU or a marketplace identifier is already used by another product") from exc
    linked = relink_products(db)
    audit(db, user, "product_update", "product", str(p.id), None, request)
    return {**_out(p), "relinked_records": linked}


@router.delete("/{product_id}")
def archive_product(product_id: int, request: Request, db: Session = Depends(get_db), user: CurrentUser = Depends(require("manage_products"))):
    p = db.get(Product, product_id)
    if not p:
        raise HTTPException(404, "Product not found")
    p.status = "archived"  # keep history; never delete products referenced by facts
    db.commit()
    audit(db, user, "product_archive", "product", str(p.id), None, request)
    return _out(p)


COLUMN_TO_IDENTIFIER = {
    "amazon_asin": "amazon_asin", "amazon_seller_sku": "amazon_seller_sku", "flipkart_fsn": "flipkart_fsn", "flipkart_sku": "flipkart_sku",
    "shopify_product_id": "shopify_product_id", "shopify_variant_id": "shopify_variant_id", "shopify_sku": "shopify_sku",
    "instamart_product_id": "instamart_product_id", "instamart_item_code": "instamart_item_code", "ean": "ean",
}


@router.post("/import")
async def import_products(request: Request, file: UploadFile = File(...), db: Session = Depends(get_db),
                          user: CurrentUser = Depends(require("manage_products"))):
    """Upsert products from a CSV (columns: internal_sku, name, category, weight_grams, pack_size, mrp, cogs,
    gst_rate, status, and any identifier column such as amazon_asin, flipkart_fsn, shopify_variant_id,
    instamart_item_code; multiple values separated by '|')."""
    text = (await file.read(10 * 1024 * 1024)).decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    created = updated = 0
    errors = []
    for n, row in enumerate(reader, start=2):
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
        sku, name = row.get("internal_sku"), row.get("name")
        if not sku or not name:
            errors.append({"row": n, "reason": "internal_sku and name are required"})
            continue
        p = db.scalar(select(Product).where(Product.internal_sku == sku))
        if p is None:
            p = Product(internal_sku=sku, name=name)
            db.add(p)
            created += 1
        else:
            updated += 1
        p.name = name
        p.category = row.get("category") or p.category
        try:
            for k in ("weight_grams", "mrp", "cogs", "gst_rate"):
                if row.get(k):
                    setattr(p, k, parse_number(row[k]))
            if row.get("pack_size"):
                p.pack_size = int(parse_number(row["pack_size"]))
        except ValueError as exc:
            errors.append({"row": n, "reason": str(exc)})
        p.status = row.get("status") or p.status or "active"
        db.flush()
        for col, id_type in COLUMN_TO_IDENTIFIER.items():
            for value in filter(None, (v.strip() for v in row.get(col, "").split("|"))):
                exists = db.scalar(select(ProductIdentifier).where(ProductIdentifier.id_type == id_type, ProductIdentifier.value == value))
                if exists is None:
                    db.add(ProductIdentifier(product_id=p.id, id_type=id_type, value=value))
                elif exists.product_id != p.id:
                    errors.append({"row": n, "reason": f"{id_type} {value} already belongs to another product"})
        db.flush()
    db.commit()
    linked = relink_products(db)
    audit(db, user, "product_import", "product", None, {"created": created, "updated": updated, "errors": len(errors)}, request)
    return {"created": created, "updated": updated, "errors": errors, "relinked_records": linked}


@router.post("/relink")
def relink(db: Session = Depends(get_db), _: CurrentUser = Depends(require("manage_products"))):
    return {"relinked_records": relink_products(db)}


@router.get("/unmapped")
def unmapped(db: Session = Depends(get_db), _: CurrentUser = Depends(require("view_products"))):
    """Marketplace identifiers present in imported data but not linked to the Product Master."""
    parts = []
    for model, chan in ((SalesPerformance, SalesPerformance.platform), (AdPerformance, AdPerformance.sales_channel),
                        (InventorySnapshot, InventorySnapshot.platform)):
        ref = func.coalesce(model.product_ref, getattr(model, "sku", model.product_ref))
        parts.append(select(chan.label("channel"), ref.label("ref"), model.product_ref_type.label("ref_type"),
                            model.product_name_raw.label("name")).where(model.product_id.is_(None), ref.is_not(None)))
    sub = union_all(*parts).subquery()
    rows = db.execute(select(sub.c.channel, sub.c.ref, sub.c.ref_type, func.max(sub.c.name), func.count())
                      .group_by(sub.c.channel, sub.c.ref, sub.c.ref_type).order_by(func.count().desc()).limit(500)).all()
    return {"items": [{"channel": c, "ref": r, "ref_type": t, "name": n, "records": k} for c, r, t, n, k in rows]}

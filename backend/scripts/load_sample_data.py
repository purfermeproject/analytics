"""Load the SYNTHETIC sample data set into the configured database (development / demos only).

    python scripts/load_sample_data.py            # import & commit all SAMPLE_ files
    python scripts/load_sample_data.py --write-files sample_data/   # also save the files to disk

The files are fabricated (see app/samples.py) and clearly prefixed SAMPLE_.
"""
from __future__ import annotations

import argparse
import csv
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from app.db import SessionLocal  # noqa: E402
from app.ingestion import pipeline as P  # noqa: E402
from app.main import bootstrap  # noqa: E402
from app.models import ImportRecord, Product, ProductIdentifier  # noqa: E402
from app.samples import all_sample_files  # noqa: E402

ID_COLS = {"amazon_asin": "amazon_asin", "amazon_seller_sku": "amazon_seller_sku", "flipkart_fsn": "flipkart_fsn",
           "flipkart_sku": "flipkart_sku", "shopify_sku": "shopify_sku", "instamart_item_code": "instamart_item_code"}


def load_products(db, data: bytes) -> None:
    for row in csv.DictReader(io.StringIO(data.decode())):
        if db.scalar(select(Product).where(Product.internal_sku == row["internal_sku"])):
            continue
        p = Product(internal_sku=row["internal_sku"], name=row["name"], category=row["category"], weight_grams=float(row["weight_grams"]),
                    pack_size=int(row["pack_size"]), mrp=float(row["mrp"]), cogs=float(row["cogs"]), gst_rate=float(row["gst_rate"]),
                    is_bundle=int(row["pack_size"]) > 1 and row["category"] == "Combos")
        db.add(p)
        db.flush()
        for col, t in ID_COLS.items():
            v = row.get(col)
            if v and not db.scalar(select(ProductIdentifier).where(ProductIdentifier.id_type == t, ProductIdentifier.value == v)):
                db.add(ProductIdentifier(product_id=p.id, id_type=t, value=v))
    db.commit()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write-files", type=Path)
    args = ap.parse_args()
    bootstrap()
    files = all_sample_files()
    if args.write_files:
        args.write_files.mkdir(parents=True, exist_ok=True)
        for name, data in files.items():
            (args.write_files / name).write_bytes(data)
        print(f"Wrote {len(files)} sample files to {args.write_files}")
    with SessionLocal() as db:
        load_products(db, files["SAMPLE_product_master.csv"])
        for name, data in files.items():
            if not name.endswith(".zip"):
                continue
            batch = P.process_upload(db, name, data, "sample-loader@localhost")
            for imp in db.scalars(select(ImportRecord).where(ImportRecord.batch_id == batch.id)):
                if imp.status in ("ready", "needs_review"):
                    P.commit_import(db, imp)
                print(f"{name}: {imp.file_name} -> {imp.status}")
        print(f"Linked {P.relink_products(db)} records to products")


if __name__ == "__main__":
    main()

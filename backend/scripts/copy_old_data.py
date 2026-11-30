"""Copy data from an older database (usually the SQLite file backend/data/purferme.db)
into the database the app uses now (DATABASE_URL), without deleting or overwriting anything.

    python scripts/copy_old_data.py /path/to/purferme.db            # copy
    python scripts/copy_old_data.py /path/to/purferme.db --check    # only report what would be copied

Rules
- Rows that already exist in the target (same record key, email, SKU, template key, import file…) are kept as they are.
- Recharges are matched on date + platform + amount + reference, so running this twice adds nothing twice.
- Settings: missing keys are added; for wallet settings, platforms missing in the target are added.
- Optional --files DIR copies original report files (backend/storage) into the configured storage.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import Integer, BigInteger, create_engine, inspect, select  # noqa: E402

from app.db import Base, get_engine  # noqa: E402
from app.main import bootstrap  # noqa: E402
from app import models  # noqa: E402,F401

SKIP = {"schema_migrations"}
target_engine = None
NATURAL = {"products": "internal_sku", "report_templates": "key"}


def source_url(arg: str) -> str:
    if "://" in arg:
        for prefix in ("postgres://", "postgresql://"):
            if arg.startswith(prefix):
                return "postgresql+psycopg://" + arg[len(prefix):]
        return arg
    p = Path(arg).expanduser().resolve()
    if not p.is_file():
        sys.exit(f"File not found: {p}")
    return f"sqlite:///{p}"


def int_pk(table) -> str | None:
    pk = list(table.primary_key.columns)
    if len(pk) == 1 and isinstance(pk[0].type, (Integer, BigInteger)) and pk[0].autoincrement in (True, "auto"):
        return pk[0].name
    return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("source", help="old database file (purferme.db) or URL")
    ap.add_argument("--check", action="store_true", help="report only, change nothing")
    ap.add_argument("--files", help="folder with original report files (backend/storage) to copy into storage")
    a = ap.parse_args()

    global target_engine
    target_engine = get_engine()
    bootstrap()  # make sure the target has all tables and migrations
    src = create_engine(source_url(a.source))
    if str(src.url) == str(target_engine.url):
        sys.exit("Source and target are the same database — nothing to do.")
    src_tables = set(inspect(src).get_table_names())
    print(f"From: {src.url.render_as_string(hide_password=True)}")
    print(f"To:   {target_engine.url.render_as_string(hide_password=True)}")
    print("Mode: CHECK ONLY (nothing is written)\n" if a.check else "")

    fk_targets = {}  # (table, column) -> referenced table
    for t in Base.metadata.sorted_tables:
        for c in t.columns:
            for fk in c.foreign_keys:
                fk_targets[(t.name, c.name)] = fk.column.table.name
    # old id -> new id for every integer-keyed table that other tables point to (products, templates, events…)
    idmap: dict[str, dict] = {ref: {} for ref in set(fk_targets.values()) if int_pk(Base.metadata.tables[ref])}

    totals = []
    with src.connect() as s, target_engine.connect() as d:
        tx = d.begin()
        for t in Base.metadata.sorted_tables:
            if t.name in SKIP or t.name not in src_tables:
                continue
            src_cols = {c["name"] for c in inspect(src).get_columns(t.name)}
            cols = [c for c in t.columns if c.name in src_cols]
            rows = [dict(r._mapping) for r in s.execute(select(*[t.c[c.name] for c in cols]))]
            if not rows:
                continue
            pk = int_pk(t)
            added = kept = 0
            for row in rows:
                old_id = row.get(pk) if pk else None
                # remap foreign keys to products / templates by natural key
                bad = False
                for (tn, cn), ref in fk_targets.items():
                    if tn == t.name and ref in idmap and row.get(cn) is not None:
                        new = idmap[ref].get(row[cn])
                        if new is None:
                            if t.c[cn].nullable:
                                row[cn] = None
                            else:
                                bad = True
                        else:
                            row[cn] = new
                if bad:
                    kept += 1
                    continue
                if pk:
                    row.pop(pk, None)
                exists = find_existing(d, t, row)
                if exists is not None:
                    if t.name == "app_settings":
                        added += merge_setting(d, t, row, exists, a.check)
                    else:
                        kept += 1
                    if t.name in idmap and pk and exists is not True:
                        idmap[t.name][old_id] = exists
                    continue
                sp = d.begin_nested()
                try:
                    res = d.execute(t.insert().values(**row))
                    sp.commit()
                    added += 1
                    if t.name in idmap and pk:
                        idmap[t.name][old_id] = res.inserted_primary_key[0]
                except Exception:
                    sp.rollback()
                    kept += 1
            totals.append((t.name, len(rows), added, kept))
        if a.check:
            tx.rollback()
        else:
            tx.commit()

    reset_sequences()
    print(f"{'table':28} {'in old db':>10} {'copied':>8} {'already there / skipped':>24}")
    for name, n, added, kept in totals:
        print(f"{name:28} {n:>10} {added:>8} {kept:>24}")
    if not totals:
        print("The old database has no data.")

    if a.files:
        copy_files(Path(a.files), a.check)
    print("\nCheck only — run again without --check to copy." if a.check else "\nDone.")


def find_existing(d, t, row):
    """Return the existing row's key (or True) if an equivalent row is already in the target."""
    name = t.name
    if name == "recharges":
        q = select(t.c.id).where(t.c.recharge_date == row["recharge_date"], t.c.ad_platform == row["ad_platform"],
                                 t.c.amount == row["amount"])
        q = q.where(t.c.reference.is_(None) if row.get("reference") is None else t.c.reference == row["reference"])
        return d.execute(q).scalar()
    if name in NATURAL:
        col = NATURAL[name]
        return d.execute(select(t.c.id).where(t.c[col] == row[col])).scalar()
    if name == "imports" and row.get("checksum"):
        q = select(t.c.id).where(t.c.checksum == row["checksum"], t.c.file_name == row.get("file_name"))
        if "sheet_name" in row:
            q = q.where(t.c.sheet_name.is_(None) if row["sheet_name"] is None else t.c.sheet_name == row["sheet_name"])
        if d.execute(q).first():
            return True
    uniques = [[c.name] for c in t.columns if c.unique or c.primary_key and not int_pk(t)]
    uniques += [[c.name for c in con.columns] for con in t.constraints if con.__class__.__name__ == "UniqueConstraint"]
    pkcols = [c.name for c in t.primary_key.columns]
    if not int_pk(t) and pkcols:
        uniques.append(pkcols)
    for cols in uniques:
        if all(row.get(c) is not None for c in cols):
            if d.execute(select(*[t.c[c] for c in cols]).where(*[t.c[c] == row[c] for c in cols])).first():
                return True
    if int_pk(t) and not any(c.unique for c in t.columns) and not uniques:
        # no natural key (audit rows, import errors, change history): match on all simple columns
        simple = [c.name for c in t.columns if c.name in row and c.name != int_pk(t)
                  and isinstance(c.type.python_type if hasattr(c.type, "python_type") else None, type)
                  and _plain(c)]
        conds = [t.c[c].is_(None) if row[c] is None else t.c[c] == row[c] for c in simple]
        found = d.execute(select(t.c[int_pk(t)]).where(*conds).limit(1)).first() if conds else None
        if found:
            return found[0]
    return None


def _plain(c) -> bool:
    try:
        return c.type.python_type in (str, int, float, bool) or c.type.python_type.__name__ in (
            "date", "datetime", "UUID", "Decimal")
    except NotImplementedError:
        return False


def merge_setting(d, t, row, _exists, check) -> int:
    cur = d.execute(select(t.c.value).where(t.c.key == row["key"])).scalar()
    new = row.get("value")
    if isinstance(cur, dict) and isinstance(new, dict):
        missing = {k: v for k, v in new.items() if k not in cur}
        if missing:
            d.execute(t.update().where(t.c.key == row["key"]).values(value={**cur, **missing}))
            return 1
    elif cur in (None, {}, []) and new not in (None, {}, []):
        d.execute(t.update().where(t.c.key == row["key"]).values(value=new))
        return 1
    return 0


def reset_sequences() -> None:
    if target_engine.dialect.name != "postgresql":
        return
    from sqlalchemy import text
    with target_engine.begin() as d:
        for t in Base.metadata.sorted_tables:
            pk = int_pk(t)
            if pk:
                d.execute(text(f"SELECT setval(pg_get_serial_sequence('{t.name}', '{pk}'), "
                               f"COALESCE((SELECT MAX({pk}) FROM {t.name}), 0) + 1, false) "
                               f"WHERE pg_get_serial_sequence('{t.name}', '{pk}') IS NOT NULL"))


def copy_files(root: Path, check: bool) -> None:
    from app.storage import get_storage
    if not root.is_dir():
        print(f"Files folder not found: {root}")
        return
    st, n = get_storage(), 0
    for f in root.rglob("*"):
        if f.is_file():
            rel = f.relative_to(root).as_posix()
            try:
                st.get(rel)
                continue
            except Exception:
                pass
            if not check:
                st.put(rel, f.read_bytes())
            n += 1
    print(f"\nOriginal report files {'to copy' if check else 'copied'}: {n}")


if __name__ == "__main__":
    main()

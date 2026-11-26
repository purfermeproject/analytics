import csv
import io

from app.ingestion.readers import read_tables
from app.ingestion.registry import load_builtin_templates
from app.ingestion.safe_zip import ExtractedFile, extract_upload, sha256


def csv_bytes(rows, preamble=None, delimiter=","):
    buf = io.StringIO()
    for p in preamble or []:
        buf.write(p + "\n")
    w = csv.writer(buf, delimiter=delimiter)
    for r in rows:
        w.writerow(r)
    return buf.getvalue().encode()


def sheets_from(name: str, data: bytes):
    out = []
    for f in extract_upload(name, data).files:
        out.extend(read_tables(f))
    return out


def one_sheet(name: str, data: bytes):
    f = ExtractedFile(name, name.split("/")[-1], data, sha256(data))
    return read_tables(f)[0]


def template(key: str):
    return next(t for t in load_builtin_templates() if t.key == key)


def upload(db, name, data, user="tester@example.com"):
    from app.ingestion.pipeline import process_upload
    return process_upload(db, name, data, user)

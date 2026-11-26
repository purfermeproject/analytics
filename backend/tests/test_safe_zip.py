import io
import stat
import zipfile

import pytest

from app.config import Settings
from app.ingestion.safe_zip import UnsafeArchiveError, extract_upload


def make_zip(files: dict[str, bytes], compression=zipfile.ZIP_DEFLATED) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression) as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return buf.getvalue()


def test_extracts_multiple_files_and_nested_folders():
    data = make_zip({"a.csv": b"x,y\n1,2\n", "Reports/Nov/b.xlsx": b"PK..", "notes.pdf": b"%PDF", "__MACOSX/._a.csv": b"junk"})
    res = extract_upload("Amazon_October_2026.zip", data)
    paths = sorted(f.archive_path for f in res.files)
    assert paths == ["Amazon_October_2026.zip/Reports/Nov/b.xlsx", "Amazon_October_2026.zip/a.csv"]
    reasons = {i["path"]: i["reason"] for i in res.ignored}
    assert "Unsupported" in reasons["Amazon_October_2026.zip/notes.pdf"]
    assert all(len(f.checksum) == 64 for f in res.files)


def test_nested_zip_is_followed():
    inner = make_zip({"inner.csv": b"a,b\n1,2\n"})
    res = extract_upload("outer.zip", make_zip({"Flipkart.zip": inner}))
    assert [f.archive_path for f in res.files] == ["outer.zip/Flipkart.zip/inner.csv"]


def test_nesting_limit():
    lvl3 = make_zip({"x.csv": b"a\n"})
    lvl2 = make_zip({"l3.zip": lvl3})
    with pytest.raises(UnsafeArchiveError, match="nesting"):
        extract_upload("l1.zip", make_zip({"l2.zip": lvl2}), Settings(max_zip_nesting_depth=2))


@pytest.mark.parametrize("name", ["../evil.csv", "/etc/passwd.csv", "a/../../b.csv", "C:/win.csv", "..\\x.csv"])
def test_path_traversal_rejected(name):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(zipfile.ZipInfo(name), b"a,b\n")
    with pytest.raises(UnsafeArchiveError):
        extract_upload("bad.zip", buf.getvalue())


def test_zip_bomb_ratio_rejected():
    data = make_zip({"bomb.csv": b"0" * 5_000_000})
    with pytest.raises(UnsafeArchiveError, match="ratio|ZIP bomb"):
        extract_upload("bomb.zip", data, Settings(max_zip_compression_ratio=50))


def test_total_uncompressed_limit():
    data = make_zip({f"f{i}.csv": bytes(range(256)) * 400 for i in range(5)}, zipfile.ZIP_STORED)
    with pytest.raises(UnsafeArchiveError, match="total"):
        extract_upload("big.zip", data, Settings(max_zip_total_uncompressed_bytes=200_000))


def test_member_count_limit():
    data = make_zip({f"f{i}.csv": b"a\n" for i in range(12)})
    with pytest.raises(UnsafeArchiveError, match="more than"):
        extract_upload("many.zip", data, Settings(max_zip_members=10))


def test_symlink_rejected():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        info = zipfile.ZipInfo("link.csv")
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        zf.writestr(info, "/etc/passwd")
    with pytest.raises(UnsafeArchiveError, match="link"):
        extract_upload("l.zip", buf.getvalue())


def test_invalid_zip_and_unsupported_upload():
    with pytest.raises(UnsafeArchiveError):
        extract_upload("broken.zip", b"not a zip")
    with pytest.raises(UnsafeArchiveError, match="Unsupported"):
        extract_upload("script.exe", b"MZ")


def test_single_report_file_upload():
    res = extract_upload("Orders.csv", b"Name,Lineitem quantity\n#1,1\n")
    assert len(res.files) == 1 and res.files[0].filename == "Orders.csv"

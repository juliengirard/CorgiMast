import json
import plistlib

import pytest

from corgimast import corgisearch as cs


@pytest.fixture
def fake_api(monkeypatch, rows_factory):
    sent = {}
    rows = rows_factory(1163, "HD 29992", 1, 61380.0, 61380.0, "1, 2a, 2b, 3")

    def search(cond, *a, **k):
        sent["conditions"] = cond
        return rows

    prods = [{"filename": f"x_{lv}.fits", "dataset": rows[0]["fileSetName"],
              "category": lv, "file_suffix": f"_l{lv}",
              "size": 1000, "access": "PUBLIC", "filters": "1F", "uri": f"x_{lv}"}
             for lv in ("1", "2a", "2b", "3")]
    monkeypatch.setattr(cs, "search", search)
    monkeypatch.setattr(cs, "list_products", lambda ids, token=None:
                        [dict(p) for p in prods])
    return sent


def test_product_level_filter(fake_api, capsys):
    cs.main(["--program", "1163", "-P", "l2b,L3", "-f", "json"])
    files = json.loads(capsys.readouterr().out)
    assert [f["filename"] for f in files] == ["x_2b.fits", "x_3.fits"]
    assert {"productLevel": "2b,3"} in fake_api["conditions"]
    assert {"program": "1163"} in fake_api["conditions"]


def test_summary_csv_details(fake_api, capsys):
    cs.main(["--program", "1163", "--summary", "--details", "-f", "csv"])
    header = capsys.readouterr().out.splitlines()[0].split(",")
    assert {"spam", "fpam", "lsam", "fsam", "cfam", "dpam", "exposure_s"} <= set(header)


def test_print_launchd_is_valid_plist(capsys):
    cs.main(["--watch", "--notify", "macos", "--print-launchd", "30"])
    pl = plistlib.loads(capsys.readouterr().out.encode())
    assert pl["StartInterval"] == 1800
    assert pl["ProgramArguments"][-3:] == ["--watch", "--notify", "macos"]
    assert pl["Label"] == "io.github.juliengirard.corgimast.watch"


def test_email_without_config_is_explained(monkeypatch):
    for k in ("CGI_SMTP_HOST", "CGI_SMTP_USER", "CGI_SMTP_PASSWORD"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(cs, "_smtp_password", lambda: None)
    with pytest.raises(RuntimeError, match="mailapp"):
        cs.notify_email("someone@example.org", "t", "b")


def test_program_from_dataset():
    assert cs.program_from_dataset("cgi_0113701001001001001_20261206t0035287") == 1137
    assert cs.program_from_dataset(
        "cgi_0110001001002001002_20260902t0156286_l1_.fits") == 1100
    assert cs.program_from_dataset("something_else.fits") is None


def test_download_goes_into_program_folders(fake_api, monkeypatch, tmp_path):
    got = []
    monkeypatch.setattr(cs, "download",
                        lambda p, d, token=None, progress=None: got.append(d) or True)
    cs.main(["--program", "1163", "-P", "l3", "--download", str(tmp_path)])
    assert got == [str(tmp_path / "1163")]
    got.clear()
    cs.main(["--program", "1163", "-P", "l3", "--download", str(tmp_path),
             "--flat"])
    assert got == [str(tmp_path)]

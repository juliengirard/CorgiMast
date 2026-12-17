import pytest

from corgimast import corgisearch as cs


def make_rows(program, target, n, start, end, level="1", exp=100.0, **kw):
    """n frames evenly spread between MJD start and end."""
    rows = []
    for i in range(n):
        t = start + (end - start) * i / max(n - 1, 1)
        r = {"fileSetName": f"cgi_{program}_{i:04d}", "program": program,
             "target_name": target, "vistype": "CGIVST_TDD_OBS",
             "spamname": "OPEN", "fpamname": "HLC12_C2R5", "lsamname": "NFOV",
             "fsamname": "R1C1", "cfamname": "1F", "dpamname": "IMAGING",
             "psfref": "F", "productLevel": level,
             "visit_start_time_mjd": t, "visit_end_time_mjd": t + 0.0005,
             "exposure_time": exp}
        r.update(kw)
        rows.append(r)
    return rows


@pytest.fixture
def rows_factory():
    return make_rows


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Tests must never touch the network."""
    def boom(*a, **k):
        raise AssertionError("network access attempted in tests")
    monkeypatch.setattr(cs.urllib.request, "urlopen", boom)

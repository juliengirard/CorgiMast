import urllib.error

import pytest

from corgimast import corgisearch as cs

# Replies captured from the live services (Dec 2026), trimmed.
SESAME = """<?xml version="1.0" encoding="UTF-8"?><Sesame><Target option="S">
<name>bet Car</name><Resolver name="Sca=Simbad (CfA, via client/server)">
<oid>3192543</oid><jpos>09:13:11.97 -69:43:01.9</jpos>
<jradeg>138.29990608</jradeg><jdedeg>-69.7172076</jdedeg>
<oname>* bet Car</oname><alias>HD 80007</alias></Resolver></Target></Sesame>"""
TAP_OK = 'main_id,ra,dec\n"* bet Car",138.29990608310192,-69.71720759721548\n'
TAP_EMPTY = "main_id,ra,dec\n"
SCRIPT_OK = "138.29990608|-69.71720760|* bet Car\n\n"
SCRIPT_ERR = ("::error:::::::::::::::::::::::::::::\n\n"
              "[3] 'zzz notastar': No known catalog could be found\n")


def test_sesame_parses_jdedeg(monkeypatch):
    monkeypatch.setattr(cs, "_fetch", lambda *a, **k: SESAME)
    out = cs._resolve_sesame("https://x/S?", "bet Car", 5)
    assert out["dec"] == pytest.approx(-69.7172076)
    assert out["main_id"] == "* bet Car"


def test_tap_and_script(monkeypatch):
    monkeypatch.setattr(cs, "_fetch", lambda *a, **k: TAP_OK)
    assert cs._resolve_tap("https://h/simbad/sim-tap/", "bet Car", 5)["ra"] \
        == pytest.approx(138.2999060831)
    monkeypatch.setattr(cs, "_fetch", lambda *a, **k: SCRIPT_OK)
    assert cs._resolve_simbad_script("https://h/simbad/sim-script",
                                     "bet Car", 5)["dec"] == pytest.approx(-69.7172076)


def test_cfa_mirror_is_first_and_down_host_is_skipped(monkeypatch):
    calls = []

    def fetch(url, data=None, timeout=15):
        host = url.split("/")[2]
        calls.append(host)
        if host == "simbad.cfa.harvard.edu":
            raise urllib.error.URLError("timed out")
        return TAP_OK

    monkeypatch.setattr(cs, "_fetch", fetch)
    out = cs.resolve_simbad("bet Car")
    assert cs.RESOLVERS[0][1].startswith("https://simbad.cfa.harvard.edu")
    assert calls == ["simbad.cfa.harvard.edu", "simbad.cds.unistra.fr"]
    assert out["server"] == "simbad.cds.unistra.fr"


def test_unknown_name_stops_immediately(monkeypatch):
    calls = []
    monkeypatch.setattr(cs, "_fetch",
                        lambda url, *a, **k: calls.append(url) or TAP_EMPTY)
    with pytest.raises(SystemExit, match="does not know"):
        cs.resolve_simbad("zzz notastar")
    assert len(calls) == 1
    monkeypatch.setattr(cs, "_fetch", lambda *a, **k: SCRIPT_ERR)
    with pytest.raises(SystemExit, match="does not know"):
        cs.resolve_simbad("zzz", [("script", "https://h/simbad/sim-script")])


def test_parse_resolvers():
    got = cs.parse_resolvers(["https://a/simbad/sim-tap/,https://a/simbad/sim-script",
                              "https://b/viz-bin/nph-sesame/-oxI/S?"])
    assert [k for k, _ in got] == ["tap", "script", "sesame"]

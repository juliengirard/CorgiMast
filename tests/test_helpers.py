import argparse
import math

import pytest

from corgimast import corgisearch as cs


@pytest.mark.parametrize("text,expected", [
    ("2b", ["2b"]), ("L2b", ["2b"]), ("l2B", ["2b"]), ("_l2b", ["2b"]),
    ("l2b,L4", ["2b", "4"]), ("1, 3", ["1", "3"]),
])
def test_norm_level(text, expected):
    assert cs.norm_level(text) == expected


def test_norm_level_rejects_unknown():
    with pytest.raises(argparse.ArgumentTypeError):
        cs.norm_level("l5")


def test_row_and_product_levels():
    assert cs.row_levels({"productLevel": "1, 2a, 2b"}) == ["1", "2a", "2b"]
    assert cs.product_level({"category": "2b", "file_suffix": "_l2b"}) == "2b"
    assert cs.product_level({"category": "", "file_suffix": "_l3"}) == "3"


def test_format_levels():
    assert cs.format_levels({"1": 10, "2a": 4}, 10) == "L1, L2a (4)"


def test_angular_separation():
    assert cs.ang_sep_arcsec(10, 20, 10, 20) == 0
    assert math.isclose(cs.ang_sep_arcsec(0, 0, 0, 1 / 60), 60, rel_tol=1e-9)


def test_box_conditions_simple_and_wrapping():
    (box,) = cs.coord_box_conditions(138.3, -69.7, 60)
    assert set(box[0]) == {"ra_ref"} and ".." in box[0]["ra_ref"]
    wrap = cs.coord_box_conditions(359.99, 0, 120)
    assert len(wrap) == 2
    assert wrap[0][0]["ra_ref"].endswith("..360")
    assert wrap[1][0]["ra_ref"].startswith("0..")


def test_mjd_conversions():
    assert cs.mjd_to_iso(cs.MJD_UNIX_EPOCH) == "1970-01-01T00:00:00"
    assert cs._date_range(61378.6, 61378.9) == "4 Dec"
    assert cs._date_range(61379.7, 61380.05) == "5\u20136 Dec"


@pytest.mark.parametrize("raw,expected", [
    ("bet Car", "\u03b2 Car"), ("bet car", "\u03b2 Car"),
    ("bet Car_1", "\u03b2 Car"), ("11 UMi", "11 UMi"), ("Neptune_1", "Neptune"),
    ("HD 29992", "HD 29992"),
])
def test_clean_target(raw, expected):
    assert cs._clean_target(raw) == expected


def test_fmt_duration():
    assert cs.fmt_duration(12.34) == "12.3s"
    assert cs.fmt_duration(95) == "1m 35s"
    assert cs.fmt_duration(7358.9) == "2h 02m 39s"


def test_setup_labels():
    base = {"fpamname": "HLC12_C2R5", "lsamname": "NFOV", "cfamname": "1F",
            "dpamname": "IMAGING"}
    assert cs._setup(base) == ("HLC12_C2R5/NFOV", "1F")
    assert cs._setup({**base, "fpamname": "ND225"}) == ("ND225 unocculted", "1F")
    assert cs._setup({**base, "dpamname": "PUPIL"})[0] == "pupil/defocus images"
    assert cs._setup({**base, "dpamname": "POL45"})[0].endswith("polarimetry")

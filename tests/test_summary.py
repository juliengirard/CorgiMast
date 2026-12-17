from corgimast import corgisearch as cs


def test_summary_and_merge(rows_factory):
    rows = (rows_factory(1119, "11 UMi", 10, 61378.65, 61378.73, "1, 2a")
            + rows_factory(1120, "11 UMi", 10, 61378.75, 61378.83, "1")
            + rows_factory(1121, "bet Car", 5, 61378.88, 61378.92, psfref="T"))
    summ = cs.merge_identical(cs.summarize(rows))
    progs = [s["program"] for s in summ]
    assert progs == ["1119 / 1120", "1121"]
    merged = summ[0]
    assert merged["datasets"] == 20
    assert merged["levels"] == "L1, L2a (10)"
    assert "HLC12_C2R5/NFOV in 1F" in merged["content"]
    assert summ[1]["content"].startswith("\u03b2 Car, PSF reference")


def test_details_fields(rows_factory):
    rows = rows_factory(1119, "11 UMi", 4, 61378.0, 61378.1, exp=30.0,
                        cfamname="1F")
    rows[-1]["cfamname"] = "1A"
    (s,) = cs.summarize(rows, details=True)
    assert s["exposure_s"] == 120.0
    assert s["exposure"] == "2m 00s"
    assert abs(s["elapsed_s"] - (0.1 + 0.0005) * 86400) < 1
    assert s["cfam"] == "1F, 1A"
    assert s["fpam"] == "HLC12_C2R5"
    assert "HLC12" not in s["content"]       # setup moved to PAM columns


def test_table_and_markdown_render(rows_factory, capsys):
    summ = cs.summarize(rows_factory(1137, "bet Car", 3, 61379.7, 61380.0),
                        details=True)
    cs.print_summary_table(summ, width=200, details=True)
    out = capsys.readouterr().out
    for head in ("Program", "Start (UTC)", "Elapsed", "Exposure", "SPAM",
                 "FPAM", "LSAM", "FSAM", "CFAM", "DPAM", "Datasets"):
        assert head in out
    cs.print_summary_markdown(summ, details=True)
    md = capsys.readouterr().out.splitlines()
    assert md[0].startswith("| Program | Content | Levels | Start (UTC)")

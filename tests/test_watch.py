from corgimast import corgisearch as cs

T = 61385.0


def run(monkeypatch, tmp_path, now, rows):
    monkeypatch.setattr(cs, "mjd_now", lambda: now)
    return cs.watch_programs(rows, str(tmp_path / "state.json"),
                             complete_after_h=12)


def kinds(events):
    return sorted((e[0], e[1]["program"]) for e in events)


def test_watch_lifecycle(monkeypatch, tmp_path, rows_factory):
    a = rows_factory(1119, "11 UMi", 20, T - 0.3, T - 0.2)
    # first run is a silent baseline
    assert run(monkeypatch, tmp_path, T, a) == []
    # new program + new level
    a2 = rows_factory(1119, "11 UMi", 20, T - 0.3, T - 0.2, "1, 2a")
    b = rows_factory(1137, "bet Car", 10, T, T + 0.08)
    assert kinds(run(monkeypatch, tmp_path, T + 0.1, a2 + b)) == \
        [("STARTED", "1137"), ("UPDATE", "1119")]
    # still observing: nothing
    b2 = rows_factory(1137, "bet Car", 30, T, T + 0.28)
    assert run(monkeypatch, tmp_path, T + 0.3, a2 + b2) == []
    # 13 h of silence -> both complete
    assert kinds(run(monkeypatch, tmp_path, T + 0.3 + 13 / 24, a2 + b2)) == \
        [("COMPLETED", "1119"), ("COMPLETED", "1137")]
    # more data after completion -> resumed
    b3 = rows_factory(1137, "bet Car", 40, T, T + 1.15)
    assert kinds(run(monkeypatch, tmp_path, T + 1.2, a2 + b3)) == \
        [("RESUMED", "1137")]


def test_format_events(rows_factory):
    (s,) = cs.summarize(rows_factory(1137, "bet Car", 3, T, T + 0.1),
                        details=True)
    title, body = cs.format_events([("STARTED", s, "")])
    assert title == "Roman CGI: started 1137"
    assert body.startswith("[STARTED] Program 1137:")

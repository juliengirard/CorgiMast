"""Download path: MAST hands out a pre-signed URL; the file must be fetched
from it without our MAST headers (S3 answers 400 if an Authorization header
is present as well)."""
import http.server
import threading
import urllib.error
import urllib.request

import pytest

from corgimast import corgisearch as cs

_real_urlopen = urllib.request.urlopen   # captured before tests patch it
DATA = b"SIMPLE  =                    T" + b"\0" * 2850


def serve(handler):
    srv = http.server.HTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_port}"


class S3(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.headers.get("Authorization"):
            self.send_response(400)
            self.end_headers()
            self.wfile.write(b"<Error><Code>InvalidArgument</Code>"
                             b"<Message>Only one auth mechanism allowed"
                             b"</Message></Error>")
            return
        self.send_response(200)
        self.send_header("Content-Length", str(len(DATA)))
        self.end_headers()
        self.wfile.write(DATA)


@pytest.fixture
def servers(monkeypatch):
    s3, s3_url = serve(S3)

    class Mast(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            if "get_product_dl_info" in self.path:
                body = ('{"url": "%s/bucket/x_l1_.fits?X-Amz-Signature=abc",'
                        ' "type": "stpubdata"}' % s3_url).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(body)
            else:
                self.send_response(404)
                self.end_headers()

    mast, mast_url = serve(Mast)
    # allow real HTTP (to these local servers only)
    monkeypatch.setattr(cs.urllib.request, "urlopen", _real_urlopen)
    monkeypatch.setattr(cs, "MAST", mast_url)
    monkeypatch.setattr(cs, "API", mast_url + "/search/roman_cgi/api/v0.1")
    monkeypatch.setattr(cs, "DL_INFO_URL", cs.API + "/get_product_dl_info")
    yield
    s3.shutdown()
    mast.shutdown()


def test_download_with_token_uses_presigned_url_without_auth(servers, tmp_path):
    prod = {"filename": "x_l1_.fits", "uri": "x/x_l1_.fits",
            "size": len(DATA), "access": "PUBLIC"}
    assert cs.download(prod, str(tmp_path), token="secret-token")
    assert (tmp_path / "x_l1_.fits").read_bytes() == DATA
    assert not (tmp_path / "x_l1_.fits.part").exists()
    # second call: already there with the right size
    assert cs.download(prod, str(tmp_path), token="secret-token")


def test_failed_download_reports_s3_error_code(servers, tmp_path, monkeypatch,
                                               capsys):
    monkeypatch.setattr(cs, "product_url",
                        lambda p, token=None: (cs.API + "/nope", {}))
    prod = {"filename": "y.fits", "uri": "y/y.fits", "size": 10,
            "access": "PUBLIC"}
    assert not cs.download(prod, str(tmp_path))
    assert "FAILED  y.fits: HTTP 404" in capsys.readouterr().err
    assert not list(tmp_path.iterdir())


def test_strip_default_port_keeps_signature_intact():
    url = ("https://bucket.s3.us-east-1.amazonaws.com:443/science/f_l1_.fits"
           "?X-Amz-Credential=ASIA%2F20261217%2Fus-east-1%2Fs3%2Faws4_request"
           "&X-Amz-SignedHeaders=host&X-Amz-Signature=abc")
    out = cs.strip_default_port(url)
    assert out.startswith("https://bucket.s3.us-east-1.amazonaws.com/science/")
    assert out.split("?", 1)[1] == url.split("?", 1)[1]     # query unchanged
    assert cs.strip_default_port("http://h:80/x") == "http://h/x"
    assert cs.strip_default_port("https://h:8443/x") == "https://h:8443/x"
    assert cs.strip_default_port("https://h/x?a=%2F") == "https://h/x?a=%2F"


@pytest.mark.parametrize("local_size,expect_download", [
    (None, True),            # missing
    (100, True),             # smaller: partial / aborted -> download again
    (len(DATA), False),      # same size -> skip
    (len(DATA) + 10, False), # larger -> keep (warn)
])
def test_existing_files_only_redownloaded_when_smaller(
        monkeypatch, tmp_path, capsys, local_size, expect_download):
    dest = tmp_path / "f.fits"
    if local_size is not None:
        dest.write_bytes(b"z" * local_size)
    calls = []

    def fake_url(p, token=None):
        calls.append(p["filename"])
        raise urllib.error.URLError("offline")       # stop before network

    monkeypatch.setattr(cs, "product_url", fake_url)
    monkeypatch.setattr(cs.time, "sleep", lambda s: None)
    prod = {"filename": "f.fits", "uri": "d/f.fits", "size": len(DATA),
            "access": "PUBLIC"}
    cs.download(prod, str(tmp_path))
    assert bool(calls) is expect_download
    err = capsys.readouterr().err
    if local_size == len(DATA) + 10:
        assert "larger than expected" in err
    if local_size == 100:
        assert "partial" in err

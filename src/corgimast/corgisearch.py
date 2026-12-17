#!/usr/bin/env python3
"""
corgisearch - Search MAST for Roman Coronagraph Instrument (CGI) data.

Part of CorgiMast (https://github.com/juliengirard/CorgiMast).

Uses the MAST "Roman CGI Search" API
  https://mast.stsci.edu/search/docs/?urls.primaryName=roman_cgi_api
  POST /search/roman_cgi/api/v0.1/search
  POST /search/roman_cgi/api/v0.1/post_list_products
  GET  /search/roman_cgi/api/v0.1/retrieve_product

Filters (combine freely; they are ANDed together):
  --days N        observations whose visit started in the last N days
  --target NAME   object name resolved by SIMBAD (CfA mirror, then CDS), matched
                  on pointing coordinates (ra_ref/dec_ref) within --radius
  --program ID    Roman program (proposal) number, e.g. 1159

Examples:
  corgisearch --days 7
  corgisearch --target "42 Peg" --days 30
  corgisearch --program 1159 --level 2b --format csv > p1159.csv
  corgisearch --target "zet Peg" --products
  corgisearch --program 1159 --days 3 --download ./cgi_data --level 1
  corgisearch --days 14 --summary            # one line per program
  corgisearch --days 14 --summary --details  # + times and SPAM..DPAM
  corgisearch --watch --notify macos --notify email:me@example.org
  corgisearch --watch --notify macos --print-launchd 30 > \
      ~/Library/LaunchAgents/io.github.juliengirard.corgimast.watch.plist
  corgisearch --program 1163 -P l3           # list only the L3 files
  corgisearch --days 30 -P l2b,l4 --download ./cgi   # fetch L2b + L4 only
  corgisearch --days 14 --summary -f markdown > week.md

Only the Python standard library is required.
Developed with the assistance of Claude (Anthropic).
"""

import argparse
import csv
import json
import math
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

try:
    from corgimast import __version__
except ImportError:  # running the file directly
    __version__ = "0.1.0"
from datetime import datetime, timedelta, timezone

MAST = "https://mast.stsci.edu"
API = MAST + "/search/roman_cgi/api/v0.1"
SEARCH_URL = API + "/search"
PRODUCTS_URL = API + "/post_list_products"
RETRIEVE_URL = API + "/retrieve_product"
# SIMBAD name resolvers, tried in order until one answers.
#   tap:    SIMBAD TAP (ADQL; ident.id lookups are name-normalised by SIMBAD)
#   script: SIMBAD script interface
#   sesame: CDS Sesame restricted to SIMBAD ("/S"), XML output
# The CfA (Harvard) SIMBAD mirror is tried first, then CDS (Strasbourg).
# Override with --resolver URL (repeatable) or $CGI_SEARCH_RESOLVERS
# (comma-separated); the type is taken from 'sim-tap', 'sim-script' or
# 'sesame' in the URL.
RESOLVERS = [
    ("tap", "https://simbad.cfa.harvard.edu/simbad/sim-tap/sync"),
    ("script", "https://simbad.cfa.harvard.edu/simbad/sim-script"),
    ("tap", "https://simbad.cds.unistra.fr/simbad/sim-tap/sync"),
    ("script", "https://simbad.cds.unistra.fr/simbad/sim-script"),
    ("sesame", "https://vizier.cfa.harvard.edu/viz-bin/nph-sesame/-oxI/S?"),
    ("sesame", "https://cds.unistra.fr/cgi-bin/nph-sesame/-oxI/S?"),
]

PAGE_SIZE = 5000          # API maximum/default "limit"
MJD_UNIX_EPOCH = 40587.0  # MJD of 1970-01-01T00:00:00 UTC

DEFAULT_COLS = [
    "fileSetName", "productLevel", "program", "target_name",
    "ra_ref", "dec_ref", "visit_start_time_mjd", "optical_element",
    "vistype", "access",
]
LEVELS = ["1", "2a", "2b", "3", "4"]


def norm_level(s):
    """'L2b', 'l2b', '2B', '_l2b' -> '2b' (argparse type; accepts 'l2b,l4')."""
    out = []
    for part in str(s).split(","):
        v = part.strip().lower().lstrip("_").lstrip("l")
        if not v:
            continue
        if v not in LEVELS:
            raise argparse.ArgumentTypeError(
                f"invalid level '{part.strip()}' (choose from "
                + ", ".join("L" + x for x in LEVELS) + ")")
        out.append(v)
    return out


def row_levels(r):
    """Levels present in a dataset row: productLevel '1, 2a, 2b' -> [...]."""
    return [x.strip().lower() for x in str(r.get("productLevel") or "").split(",")
            if x.strip()]


def product_level(p):
    """Level of one product (file) from list_products: '2b', '3', ..."""
    cat = str(p.get("category") or "").strip().lower()
    if cat in LEVELS:
        return cat
    return (p.get("file_suffix") or "").lower().lstrip("_").lstrip("l")


def format_levels(counts, n):
    """{'1':148,'2a':40} with n=148 -> 'L1, L2a (40)'; full coverage = no count."""
    parts = []
    for lv in LEVELS:
        c = counts.get(lv, 0)
        if c:
            parts.append(f"L{lv}" if c == n else f"L{lv} ({c})")
    return ", ".join(parts)

USER_AGENT = f"corgisearch/{__version__} (+https://github.com/juliengirard/CorgiMast)"


# --------------------------------------------------------------------------
# HTTP helpers
# --------------------------------------------------------------------------
def _headers(token=None, json_body=False):
    h = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if json_body:
        h["Content-Type"] = "application/json"
    if token:
        h["Authorization"] = "token " + token
    return h


def http_json(url, payload=None, token=None, timeout=120, retries=2):
    """GET (payload None) or POST JSON; return parsed JSON (or {} on 204)."""
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data,
                                 headers=_headers(token, data is not None))
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                if r.status == 204:
                    return {}
                body = r.read()
                return json.loads(body) if body else {}
        except urllib.error.HTTPError as e:
            detail = e.read().decode(errors="replace")[:500]
            if e.code >= 500 and attempt < retries:
                time.sleep(2 * (attempt + 1))
                continue
            sys.exit(f"ERROR: HTTP {e.code} from {url}\n{detail}")
        except urllib.error.URLError as e:
            if attempt < retries:
                time.sleep(2 * (attempt + 1))
                continue
            sys.exit(f"ERROR: could not reach {url}: {e.reason}")


# --------------------------------------------------------------------------
# SIMBAD name resolution (CDS Sesame, SIMBAD only)
# --------------------------------------------------------------------------
class ResolveError(Exception):
    """Server answered, but the reply has no usable position."""


class NotFound(ResolveError):
    """SIMBAD itself says the identifier is unknown (no point retrying)."""


def _fetch(url, data=None, timeout=15):
    req = urllib.request.Request(url, data=data,
                                 headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="replace")


def _resolve_sesame(base, name, timeout):
    """CDS Sesame XML (-oxI). Coordinates are <jradeg>/<jdedeg>."""
    xml = _fetch(base + urllib.parse.quote(name), timeout=timeout)
    root = ET.fromstring(xml)
    for res in root.iter("Resolver"):
        ra = res.findtext("jradeg")
        de = res.findtext("jdedeg") or res.findtext("jdecdeg")
        if ra and de:
            return {
                "main_id": (res.findtext("oname") or name).strip(),
                "ra": float(ra), "dec": float(de),
                "aliases": [a.text.strip() for a in res.findall("alias")
                            if a.text],
            }
    info = " ".join(t.strip() for t in root.itertext() if "Nothing found"
                    in t or "*** " in t)
    if "Nothing found" in info:
        raise NotFound(info.strip())
    raise ResolveError(info or "no position in reply")


def _resolve_tap(base, name, timeout):
    """SIMBAD TAP sync query; ident.id comparisons are normalised by SIMBAD
    ('bet Car', '* bet Car' and 'HD 80007' all match)."""
    import io
    adql = ("SELECT TOP 1 basic.main_id, basic.ra, basic.dec FROM basic "
            "JOIN ident ON ident.oidref = basic.oid "
            "WHERE ident.id = '" + name.replace("'", "''") + "'")
    url = base if base.rstrip("/").endswith("sync") else \
        base.rstrip("/") + "/sync"
    body = urllib.parse.urlencode({"REQUEST": "doQuery", "LANG": "ADQL",
                                   "FORMAT": "csv", "QUERY": adql}).encode()
    text = _fetch(url, body, timeout=timeout)
    rows = list(csv.reader(io.StringIO(text)))
    if not rows or [c.strip().lower() for c in rows[0][:3]] != \
            ["main_id", "ra", "dec"]:
        raise ResolveError("unexpected TAP reply: " + text[:120].strip())
    for r in rows[1:]:
        if len(r) >= 3 and r[1] and r[2]:
            return {"main_id": r[0].strip(), "ra": float(r[1]),
                    "dec": float(r[2]), "aliases": []}
    raise NotFound("identifier not found in SIMBAD")


def _resolve_simbad_script(base, name, timeout):
    """SIMBAD sim-script: one line 'ra_deg|dec_deg|main_id'."""
    script = ("output console=off script=off\n"
              'format object "%COO(d;A|D)|%IDLIST(1)"\n'
              f"query id {name}\n")
    text = _fetch(base, urllib.parse.urlencode({"script": script}).encode(),
                  timeout=timeout)
    if "::error::" in text:
        msg = text.split("::error::", 1)[1].strip().splitlines()
        raise NotFound(" ".join(l for l in msg if l.strip(":"))[:200]
                       or "identifier not found in SIMBAD")
    for line in text.splitlines():
        parts = [p.strip() for p in line.split("|")]
        if len(parts) >= 2:
            try:
                ra, de = float(parts[0]), float(parts[1])
            except ValueError:
                continue
            return {"main_id": parts[2] if len(parts) > 2 else name,
                    "ra": ra, "dec": de, "aliases": []}
    raise ResolveError("no coordinates in reply")


def resolve_simbad(name, resolvers=None, timeout=15, verbose=False):
    """
    Resolve a name with SIMBAD, trying each server in turn.
    Returns dict(name, main_id, ra, dec, aliases, server).
    A server that is down/slow is skipped; one that says the name is
    unknown is reported, and the next server is still tried.
    """
    resolvers = resolvers or RESOLVERS
    problems, dead = [], set()
    for kind, base in resolvers:
        host = urllib.parse.urlparse(base).netloc
        if host in dead:          # host already unreachable: don't wait again
            continue
        try:
            fn = {"tap": _resolve_tap, "script": _resolve_simbad_script,
                  "sesame": _resolve_sesame}[kind]
            out = fn(base, name, timeout)
            out.update(name=name, server=host)
            if verbose:
                print(f"# resolved via {host}", file=sys.stderr)
            return out
        except NotFound as e:
            # SIMBAD answered authoritatively: the name is unknown there.
            sys.exit(f"ERROR: SIMBAD ({host}) does not know '{name}': {e}\n"
                     "Tip: try another form of the name, e.g. 'HD 80007' "
                     "or 'bet Car'.")
        except ResolveError as e:
            problems.append(f"{host}: {e}")
        except urllib.error.HTTPError as e:      # server up, endpoint failed
            problems.append(f"{host}: HTTP {e.code}")
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            dead.add(host)
            problems.append(f"{host}: {getattr(e, 'reason', e)}")
        except (ET.ParseError, ValueError) as e:
            problems.append(f"{host}: bad reply ({e})")
        if verbose:
            print(f"# resolver {problems[-1]}", file=sys.stderr)
    sys.exit(f"ERROR: no SIMBAD server could be reached to resolve "
             f"'{name}'.\n  " + "\n  ".join(problems)
             + "\nTip: use --resolver to point at another mirror.")


def parse_resolvers(urls):
    out = []
    for u in urls:
        for part in u.split(","):
            part = part.strip()
            if part:
                kind = ("tap" if "sim-tap" in part else
                        "script" if "sim-script" in part else "sesame")
                out.append((kind, part))
    return out


def ang_sep_arcsec(ra1, dec1, ra2, dec2):
    """Great-circle separation (haversine), degrees in, arcsec out."""
    r1, d1, r2, d2 = map(math.radians, (ra1, dec1, ra2, dec2))
    h = (math.sin((d2 - d1) / 2) ** 2
         + math.cos(d1) * math.cos(d2) * math.sin((r2 - r1) / 2) ** 2)
    return math.degrees(2 * math.asin(min(1.0, math.sqrt(h)))) * 3600.0


def coord_box_conditions(ra, dec, radius_arcsec):
    """
    List of condition-sets (each a list of dicts) covering a box around
    (ra, dec). More than one set is returned when the box wraps RA=0/360.
    """
    r = radius_arcsec / 3600.0
    dlo, dhi = max(-90.0, dec - r), min(90.0, dec + r)
    dec_cond = {"dec_ref": f"{dlo:.7f}..{dhi:.7f}"}
    if abs(dec) + r >= 89.9:                       # near a pole: no RA cut
        return [[dec_cond]]
    w = r / math.cos(math.radians(dec))
    lo, hi = ra - w, ra + w
    if lo < 0:
        return [[{"ra_ref": f"{lo + 360:.7f}..360"}, dec_cond],
                [{"ra_ref": f"0..{hi:.7f}"}, dec_cond]]
    if hi >= 360:
        return [[{"ra_ref": f"{lo:.7f}..360"}, dec_cond],
                [{"ra_ref": f"0..{hi - 360:.7f}"}, dec_cond]]
    return [[{"ra_ref": f"{lo:.7f}..{hi:.7f}"}, dec_cond]]


# --------------------------------------------------------------------------
# Time helpers
# --------------------------------------------------------------------------
def mjd_now():
    return time.time() / 86400.0 + MJD_UNIX_EPOCH


def mjd_to_iso(mjd):
    if mjd is None:
        return ""
    dt = datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(
        days=float(mjd) - MJD_UNIX_EPOCH)
    return dt.strftime("%Y-%m-%dT%H:%M:%S")


# --------------------------------------------------------------------------
# MAST search
# --------------------------------------------------------------------------
def search(conditions, select_cols, max_results=None, token=None,
           dry_run=False, verbose=False):
    """Run one search, paging until all (or max_results) rows are fetched."""
    rows, offset, total = [], 0, None
    while True:
        limit = PAGE_SIZE
        if max_results is not None:
            limit = min(limit, max_results - len(rows))
            if limit <= 0:
                break
        payload = {
            "conditions": conditions,
            "select_cols": select_cols,
            "limit": limit,
            "offset": offset,
            "sort_by": ["visit_start_time_mjd", "fileSetName"],
            "sort_desc": [True, False],
        }
        if dry_run:
            print("POST", SEARCH_URL)
            print(json.dumps(payload, indent=2))
            return []
        if verbose:
            print(f"# query offset={offset} conditions={conditions}",
                  file=sys.stderr)
        res = http_json(SEARCH_URL, payload, token=token)
        for m in res.get("messages", []) or []:
            print(f"# MAST: {m}", file=sys.stderr)
        page = res.get("results", []) or []
        total = res.get("totalResults", total)
        rows.extend(page)
        offset += len(page)
        if not page or (total is not None and total >= 0 and offset >= total):
            break
    return rows


def list_products(dataset_ids, token=None):
    prods = []
    for i in range(0, len(dataset_ids), 200):
        res = http_json(PRODUCTS_URL,
                        {"dataset_ids": dataset_ids[i:i + 200]}, token=token)
        prods.extend(res.get("products", []) or [])
    return prods


DL_INFO_URL = API + "/get_product_dl_info"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Return 3xx responses instead of following them, so we can fetch the
    target ourselves without forwarding our headers."""
    def redirect_request(self, *args, **kwargs):
        return None


def strip_default_port(url):
    """'https://host:443/path?q' -> 'https://host/path?q' (query untouched).

    Pre-signed S3 URLs sign the ``Host`` header. MAST writes them with an
    explicit ``:443``; browsers and curl drop a default port from ``Host`` but
    Python's urllib keeps it, which makes S3 answer 403 SignatureDoesNotMatch.
    """
    parts = urllib.parse.urlsplit(url)
    default = {"https": 443, "http": 80}.get(parts.scheme)
    try:
        port = parts.port
    except ValueError:
        return url
    if port is None or port != default:
        return url
    host = parts.netloc.rsplit(":", 1)[0]
    return urllib.parse.urlunsplit(parts._replace(netloc=host))


def product_url(product, token=None):
    """
    Where to download a product from.

    MAST hands out a short-lived (5 min) pre-signed cloud URL, e.g. on AWS S3.
    That URL carries its own credentials, so it must be fetched *without* our
    MAST headers: S3 rejects a request that also has an ``Authorization``
    header with HTTP 400. Returns ``(url, headers)``.
    """
    name = product.get("uri") or product["filename"]
    try:
        info = http_json(DL_INFO_URL + "?" + urllib.parse.urlencode(
            {"product_name": name}), token=token, retries=1)
        url = (info or {}).get("url") or ""
    except SystemExit:          # http_json exits on HTTP errors; fall back
        url = ""
    if not url:                 # older servers: ask /retrieve_product
        req = urllib.request.Request(RETRIEVE_URL + "?" + urllib.parse.urlencode(
            {"product_name": name}), headers=_headers(token))
        opener = urllib.request.build_opener(_NoRedirect)
        try:
            with opener.open(req, timeout=60) as r:      # served directly
                return r.geturl(), _headers(token)
        except urllib.error.HTTPError as e:
            if e.code in (301, 302, 303, 307, 308) and e.headers.get("Location"):
                url = urllib.parse.urljoin(RETRIEVE_URL, e.headers["Location"])
            else:
                raise
    if url.startswith(("http://", "https://")) and \
            urllib.parse.urlparse(url).netloc != urllib.parse.urlparse(MAST).netloc:
        return strip_default_port(url), {"User-Agent": USER_AGENT}  # pre-signed
    return urllib.parse.urljoin(API + "/", url), _headers(token)


def program_from_dataset(name):
    """Program number from a CGI dataset/file name, or None.

    'cgi_0113701001001001001_20261206t0035287' -> 1137: the visit ID is
    '0' + PPPP (program) + execution plan, pass, visit, ...
    """
    import re
    m = re.match(r"cgi_0(\d{4})\d{14}_", os.path.basename(str(name or "")))
    return int(m.group(1)) if m else None


def program_dir(outdir, product, program_of=None):
    """outdir/<program>, e.g. ONSKY/1137 (outdir/unknown_program if unknown)."""
    ds = product.get("dataset") or product.get("filename")
    prog = (program_of or {}).get(ds)
    if prog in (None, ""):
        prog = program_from_dataset(ds) or program_from_dataset(
            product.get("filename"))
    return os.path.join(outdir, str(prog) if prog not in (None, "")
                        else "unknown_program")


def _fmt_mb(n):
    return f"{n / 1e9:.2f} GB" if n >= 1e9 else f"{n / 1e6:.1f} MB"


def _fmt_eta(sec):
    if sec is None or sec != sec or sec == float("inf"):
        return "--:--"
    sec = int(sec)
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}h{m:02d}m" if h else f"{m}:{s:02d}"


class Progress:
    """Overall download progress on stderr.

    On a terminal: one self-updating bar (files done / remaining, bytes,
    speed, ETA, current file) with per-file messages printed above it.
    Otherwise (log files, pipes): plain '[n/total] message' lines.
    """

    def __init__(self, n_files, n_bytes, stream=None, width=None):
        import shutil
        self.stream = stream or sys.stderr
        self.tty = hasattr(self.stream, "isatty") and self.stream.isatty()
        self.n_files, self.n_bytes = n_files, max(n_bytes, 0)
        self.files_done = self.ok = self.failed = self.skipped = 0
        self.bytes_done = 0          # finished files (incl. skipped)
        self.cur_name, self.cur_size, self.cur_bytes = "", 0, 0
        self.transferred = 0         # bytes actually downloaded this run
        self.t0 = time.time()
        self._last = 0.0
        self.width = width or shutil.get_terminal_size((100, 20)).columns

    # -- per-file events ------------------------------------------------
    def start_file(self, name, size):
        self.cur_name, self.cur_size, self.cur_bytes = name, size or 0, 0
        self.draw(force=True)

    def advance(self, n):
        self.cur_bytes += n
        self.transferred += n
        self.draw()

    def restart_file(self):          # retry: discard the bytes of this file
        self.transferred -= self.cur_bytes
        self.cur_bytes = 0

    def end_file(self, status):      # 'ok' | 'skipped' | 'failed'
        self.files_done += 1
        self.bytes_done += self.cur_size
        setattr(self, status, getattr(self, status) + 1)
        self.cur_name, self.cur_size, self.cur_bytes = "", 0, 0
        self.draw(force=True)

    # -- output ---------------------------------------------------------
    def log(self, msg):
        if self.tty:
            self.stream.write("\r\033[K" + msg + "\n")
            self.draw(force=True)
        else:
            n = min(self.files_done + 1, self.n_files)
            self.stream.write(f"[{n}/{self.n_files}] {msg.strip()}\n")
        self.stream.flush()

    def line(self):
        done_b = self.bytes_done + self.cur_bytes
        frac = done_b / self.n_bytes if self.n_bytes else (
            self.files_done / self.n_files if self.n_files else 1)
        el = max(time.time() - self.t0, 1e-6)
        rate = self.transferred / el
        left_b = max(self.n_bytes - done_b, 0)
        eta = left_b / rate if rate > 0 else None
        remaining = self.n_files - self.files_done
        stats = (f" {self.files_done}/{self.n_files} files, {remaining} left"
                 f" | {_fmt_mb(done_b)}/{_fmt_mb(self.n_bytes)}"
                 f" | {rate / 1e6:.1f} MB/s | ETA {_fmt_eta(eta)}")
        if self.failed:
            stats += f" | {self.failed} failed"
        if self.cur_name and self.cur_size:
            name = self.cur_name if len(self.cur_name) <= 30 else \
                "\u2026" + self.cur_name[-29:]
            stats += f" | {name} {100 * self.cur_bytes // self.cur_size}%"
        bar_w = max(10, min(30, self.width - len(stats) - 4))
        fill = int(round(bar_w * min(frac, 1)))
        return f"[{'#' * fill}{'.' * (bar_w - fill)}]{stats}"[: self.width - 1]

    def draw(self, force=False):
        if not self.tty:
            return
        now = time.time()
        if not force and now - self._last < 0.2:
            return
        self._last = now
        self.stream.write("\r\033[K" + self.line())
        self.stream.flush()

    def close(self):
        if self.tty:
            self.draw(force=True)
            self.stream.write("\n")
            self.stream.flush()


def download(product, outdir, token=None, progress=None):
    """Download one product into outdir; returns True on success."""
    os.makedirs(outdir, exist_ok=True)
    dest = os.path.join(outdir, product["filename"])
    want = product.get("size")
    log = progress.log if progress else \
        (lambda m: print(m, file=sys.stderr))
    if progress:
        progress.start_file(product["filename"], want)

    def finish(status):
        if progress:
            progress.end_file(status)
        return status != "failed"
    if os.path.exists(dest):
        have = os.path.getsize(dest)
        if not want or have >= want:
            # complete (or size unknown): keep it
            note = "" if not want or have == want else \
                f"  (larger than expected: {have} > {want} bytes, kept)"
            log(f"  exists  {dest}{note}")
            return finish("skipped")
        log(f"  partial {dest} ({have}/{want} bytes), downloading again")
    for attempt in range(3):
        if progress and attempt:
            progress.restart_file()
        try:
            url, headers = product_url(product, token)
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=600) as r, \
                    open(dest + ".part", "wb") as f:
                while True:
                    chunk = r.read(1 << 20)
                    if not chunk:
                        break
                    f.write(chunk)
                    if progress:
                        progress.advance(len(chunk))
            size = os.path.getsize(dest + ".part")
            if product.get("size") and size != product["size"]:
                raise OSError(f"got {size} bytes, expected {product['size']}")
            os.replace(dest + ".part", dest)
            log(f"  saved   {dest}")
            return finish("ok")
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")
            code = ""
            if "<Code>" in detail:                      # S3 XML error body
                code = detail.split("<Code>")[1].split("</Code>")[0]
            msg = f"HTTP {e.code}" + (f" {code}" if code else "")
            if e.code in (400, 403) and code in ("ExpiredToken",
                                                 "AccessDenied", "RequestExpired") \
                    or e.code >= 500:
                last = msg
                continue                                # fresh URL and retry
            last = msg
            break
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            last = str(getattr(e, "reason", e))
            time.sleep(2 * (attempt + 1))
    try:
        os.remove(dest + ".part")
    except OSError:
        pass
    log(f"  FAILED  {product['filename']}: {last} "
        f"({product.get('access', '?')})")
    return finish("failed")


# --------------------------------------------------------------------------
# Output
# --------------------------------------------------------------------------
def print_table(rows, cols):
    if not rows:
        return
    disp = []
    for r in rows:
        d = {}
        for c in cols:
            v = r.get(c)
            if c == "visit_start_time_mjd" and v is not None:
                v = mjd_to_iso(v)
            elif isinstance(v, float):
                v = f"{v:.6f}" if c in ("ra_ref", "dec_ref") else f"{v:.2f}"
            d[c] = "" if v is None else str(v)
        disp.append(d)
    hdr = {c: ("visit_start_utc" if c == "visit_start_time_mjd" else c)
           for c in cols}
    w = {c: max(len(hdr[c]), *(len(d[c]) for d in disp)) for c in cols}
    print("  ".join(hdr[c].ljust(w[c]) for c in cols))
    print("  ".join("-" * w[c] for c in cols))
    for d in disp:
        print("  ".join(d[c].ljust(w[c]) for c in cols))


# --------------------------------------------------------------------------
# Per-program summary
# --------------------------------------------------------------------------
SUMMARY_COLS = ["program", "program_title", "target_name", "vistype",
                "spamname", "fpamname", "fsamname", "lsamname", "cfamname",
                "dpamname", "psfref", "visit_start_time_mjd",
                "visit_end_time_mjd", "exposure_time", "productLevel",
                "access"]

VISIT_TYPES = {  # CGIVST_* visit types -> short readable labels
    "TDD_OBS": "science obs",
    "TDD_OBS_HOWFSC": "science obs with HOWFSC",
    "TDD_SETUP_HOWFSC": "dark-hole dig (HOWFSC)",
    "CAL_FLAT": "flat field",
    "CAL_CORETHRPT": "core throughput calibration",
    "CAL_ABSFLUX": "absolute flux calibration",
    "CAL_ABSFLUX_FAINT": "absolute flux calibration",
    "CAL_ABSFLUX_BRIGHT": "absolute flux calibration",
    "CAL_TGTREF_PHOT": "target/reference photometry",
    "CAL_BORESIGHT": "boresight calibration",
    "CAL_PUPIL_IMAGING": "pupil imaging",
    "CAL_PSF": "PSF calibration",
    "CAL_DARK": "darks",
    "ENG_PUPILCAL": "pupil calibration",
    "ENG_PFAC": "phase retrieval (PFAC)",
    "ENG_OTA_WVFRNT": "OTA wavefront",
    "UTI_POINT_REFINE": "pointing refinement",
    "UTI_GENERIC_STAR": "star acquisition",
}

_GREEK = {
    "alf": "α", "bet": "β", "gam": "γ", "del": "δ",
    "eps": "ε", "zet": "ζ", "eta": "η", "tet": "θ",
    "the": "θ", "iot": "ι", "kap": "κ", "lam": "λ",
    "mu.": "μ", "mu": "μ", "nu.": "ν", "nu": "ν",
    "ksi": "ξ", "xi": "ξ", "omi": "ο", "pi.": "π",
    "pi": "π", "rho": "ρ", "sig": "σ", "tau": "τ",
    "ups": "υ", "phi": "φ", "chi": "χ", "psi": "ψ",
    "ome": "ω",
}


def _clean_target(name, greek=True):
    """Normalise MAST target names: 'bet car' / 'bet Car_1' -> 'β Car'."""
    import re
    n = re.sub(r"_\d+$", "", (name or "").strip())
    if not n:
        return ""
    words = n.split()
    if len(words) == 2 and len(words[1]) == 3 and words[1].isalpha():
        if words[1].islower():                      # 'car' -> 'Car'; keep 'UMi'
            words[1] = words[1].capitalize()
        g = _GREEK.get(words[0].lower())
        if greek and g:
            words[0] = g
    return " ".join(words)


def _vis_label(v):
    if not v:
        return None
    k = v.upper().replace("CGIVST_", "")
    return VISIT_TYPES.get(k, k.lower().replace("_", " "))


def _utc(mjd):
    return datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(
        days=mjd - MJD_UNIX_EPOCH)


def _date_range(lo, hi):
    """MJD range -> '4 Dec', '5–6 Dec', '30 Nov–2 Dec' (UTC)."""
    a, b = _utc(lo), _utc(hi)
    if a.date() == b.date():
        return f"{a.day} {a:%b}"
    if a.year != b.year:
        return f"{a.day} {a:%b %Y}–{b.day} {b:%b %Y}"
    if a.month == b.month:
        return f"{a.day}–{b.day} {a:%b}"
    return f"{a.day} {a:%b}–{b.day} {b:%b}"


def _top(counter, n):
    items = [k for k, _ in sorted(counter.items(), key=lambda kv: -kv[1]) if k]
    return items[:n] + (["…"] if len(items) > n else [])


def _join(items):
    items = list(items)
    if len(items) <= 1:
        return "".join(items)
    if len(items) == 2:
        return f"{items[0]} and {items[1]}"
    return ", ".join(items)


def _setup(r):
    """(configuration label, filter) from mechanism names."""
    fpam = (r.get("fpamname") or "").upper()
    lsam = (r.get("lsamname") or "").upper()
    dpam = (r.get("dpamname") or "").upper()
    cfam = r.get("cfamname") or ""
    if dpam == "PUPIL" or dpam.startswith("DEFOCUS"):
        return "pupil/defocus images", cfam
    if fpam.startswith("ND"):
        label = f"{fpam} unocculted"
    else:
        label = "/".join(x for x in (fpam, lsam)
                         if x and x != "OPEN" and not x.startswith("OPEN_"))
        label = label or "direct imaging"
    if dpam.startswith("POL"):
        label += " polarimetry"
    return label, cfam


PAMS = [  # (column header, metadata column, description)
    ("SPAM", "spamname", "Shaped Pupil Alignment Mechanism"),
    ("FPAM", "fpamname", "Focal Plane Alignment Mechanism"),
    ("LSAM", "lsamname", "Lyot Stop Alignment Mechanism"),
    ("FSAM", "fsamname", "Field Stop Alignment Mechanism"),
    ("CFAM", "cfamname", "Color Filter Alignment Mechanism"),
    ("DPAM", "dpamname", "Dispersion/Polarization Alignment Mechanism"),
]


def fmt_duration(seconds):
    """7358.9 -> '2h 02m 39s'; 95 -> '1m 35s'; 12.3 -> '12.3s'."""
    if seconds is None:
        return ""
    s = float(seconds)
    if s < 60:
        return f"{s:.1f}s"
    s = int(round(s))
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    if h:
        return f"{h}h {m:02d}m {sec:02d}s"
    return f"{m}m {sec:02d}s"


def _counts_str(counter, sep=", ", limit=6):
    """{'NFOV': 70, 'OPEN': 4} -> 'NFOV, OPEN' (most used first)."""
    items = [k for k, _ in sorted(counter.items(), key=lambda kv: -kv[1])]
    if len(items) > limit:
        items = items[:limit] + [f"+{len(items) - limit}"]
    return sep.join(items)


def summarize(rows, max_items=3, greek=True, details=False):
    """Group dataset rows by program; return list of summary dicts.

    With ``details=True`` the instrument setup is left out of ``content``
    (it is shown per mechanism instead). Timing fields are always filled in:

    * ``start_utc``: start of the first frame;
    * ``elapsed_s``: end of the last frame minus ``start_utc``;
    * ``exposure_s``: sum of ``exposure_time`` over all frames (datasets).
    """
    groups = {}
    for r in rows:
        g = groups.setdefault(r.get("program"), {
            "title": set(), "targets": {}, "psf": set(), "vis": {},
            "setups": {}, "filters": {}, "levels": {}, "n": 0,
            "lo": float("inf"), "hi": float("-inf"), "end": float("-inf"),
            "exp": 0.0, "pams": {k: {} for _, k, _ in PAMS}})
        g["n"] += 1
        if r.get("program_title"):
            g["title"].add(r["program_title"].strip())
        t = _clean_target(r.get("target_name"), greek)
        if t:
            g["targets"][t] = g["targets"].get(t, 0) + 1
            if str(r.get("psfref", "")).upper() in ("T", "TRUE", "1"):
                g["psf"].add(t)
        v = _vis_label(r.get("vistype"))
        if v:
            g["vis"][v] = g["vis"].get(v, 0) + 1
        label, filt = _setup(r)
        g["setups"][label] = g["setups"].get(label, 0) + 1
        g["filters"].setdefault(label, set()).add(filt)
        for lv in row_levels(r):
            g["levels"][lv] = g["levels"].get(lv, 0) + 1
        for _, k, _ in PAMS:
            val = (r.get(k) or "").strip()
            if val:
                g["pams"][k][val] = g["pams"][k].get(val, 0) + 1
        try:
            g["exp"] += float(r.get("exposure_time") or 0)
        except (TypeError, ValueError):
            pass
        m = r.get("visit_start_time_mjd")
        if m is not None:
            g["lo"], g["hi"] = min(g["lo"], m), max(g["hi"], m)
            e = r.get("visit_end_time_mjd")
            g["end"] = max(g["end"], e if e is not None else m)

    out = []
    for prog in sorted(groups, key=lambda p: (p is None, p or 0)):
        g = groups[prog]
        tg = [f"{t} (PSF ref)" if t in g["psf"] and len(g["targets"]) > 1
              else t for t in _top(g["targets"], 4)]
        parts = []
        if g["title"]:
            parts.append("; ".join(sorted(g["title"])))
        if tg:
            head = _join(tg)
            if len(g["targets"]) == 1 and g["psf"]:
                head += ", PSF reference"
            parts.append(head)
        if g["vis"]:
            parts.append(_join(_top(g["vis"], max_items)))
        if g["setups"] and not details:
            labels = []
            for lab in _top(g["setups"], max_items):
                f = sorted(x for x in g["filters"].get(lab, ()) if x)
                labels.append(f"{lab} in {'/'.join(f)}" if f else lab)
            parts.append(_join(labels))
        content = ", ".join(parts)
        has_t = g["lo"] != float("inf")
        if has_t:
            content += f" ({_date_range(g['lo'], g['hi'])})"
        elapsed = (g["end"] - g["lo"]) * 86400.0 if has_t else None
        s = {
            "program": "" if prog is None else str(prog),
            "content": content,
            "datasets": g["n"],
            "levels": format_levels(g["levels"], g["n"]),
            "level_counts": dict(g["levels"]),
            "first_utc": mjd_to_iso(g["lo"]) if has_t else "",
            "last_utc": mjd_to_iso(g["hi"]) if has_t else "",
            "start_utc": mjd_to_iso(g["lo"])[:16].replace("T", " ") if has_t else "",
            "elapsed_s": round(elapsed, 1) if elapsed is not None else None,
            "exposure_s": round(g["exp"], 3),
            "elapsed": fmt_duration(elapsed),
            "exposure": fmt_duration(g["exp"]) if g["exp"] else "",
            "targets": "; ".join(sorted(g["targets"])),
            "_lo": g["lo"], "_end": g["end"], "_pams": g["pams"],
        }
        for hdr, k, _ in PAMS:
            s[hdr.lower()] = _counts_str(g["pams"][k])
        out.append(s)
    return out


def merge_identical(summ, details=False):
    """Merge programs whose Content (and, with details, whose mechanism
    positions) are identical: '1119 / 1120'. Elapsed time of a merged row
    runs from the first start to the last end of the merged programs."""
    out, idx = [], {}
    for s in summ:
        k = s["content"]
        if details:
            k += "|" + "|".join(s[h.lower()] for h, _, _ in PAMS)
        if k not in idx:
            idx[k] = len(out)
            out.append(dict(s))
            continue
        m = out[idx[k]]
        m["program"] += " / " + s["program"]
        m["datasets"] += s["datasets"]
        lc = dict(m["level_counts"])
        for lv, v in s["level_counts"].items():
            lc[lv] = lc.get(lv, 0) + v
        m["level_counts"] = lc
        m["levels"] = format_levels(lc, m["datasets"])
        m["first_utc"] = min(m["first_utc"], s["first_utc"])
        m["last_utc"] = max(m["last_utc"], s["last_utc"])
        m["start_utc"] = min(m["start_utc"], s["start_utc"])
        m["_lo"], m["_end"] = min(m["_lo"], s["_lo"]), max(m["_end"], s["_end"])
        if m["_lo"] != float("inf"):
            m["elapsed_s"] = round((m["_end"] - m["_lo"]) * 86400.0, 1)
            m["elapsed"] = fmt_duration(m["elapsed_s"])
        m["exposure_s"] = round(m["exposure_s"] + s["exposure_s"], 3)
        m["exposure"] = fmt_duration(m["exposure_s"]) if m["exposure_s"] else ""
        pams = {}
        for _, pk, _ in PAMS:
            c = dict(m["_pams"][pk])
            for val, n in s["_pams"][pk].items():
                c[val] = c.get(val, 0) + n
            pams[pk] = c
        m["_pams"] = pams
        for hdr, pk, _ in PAMS:
            m[hdr.lower()] = _counts_str(pams[pk])
    return out


def summary_columns(counts=True, levels=True, details=False):
    """(header, key, align, mode) — mode: wrap | lines (one value per line)."""
    cols = [("Program", "program", "l", "plain"),
            ("Content", "content", "l", "wrap")]
    if levels:
        cols.append(("Levels", "levels", "l", "wrap"))
    if details:
        cols += [("Start (UTC)", "start_utc", "l", "plain"),
                 ("Elapsed", "elapsed", "r", "plain"),
                 ("Exposure", "exposure", "r", "plain")]
        cols += [(h, h.lower(), "l", "lines") for h, _, _ in PAMS]
    if counts:
        cols.append(("Datasets", "datasets", "r", "plain"))
    return cols


def print_summary_table(summ, width=None, counts=True, levels=True,
                        details=False):
    """Text table with word-wrapped Content; with details, timing columns and
    one column per mechanism (several positions are listed one per line)."""
    import shutil
    import textwrap
    term = shutil.get_terminal_size((110, 20)).columns
    width = width or (max(term, 150) if details else min(term, 130))
    cols = summary_columns(counts, levels, details)

    def lines_of(s, k, mode):
        v = str(s.get(k, "") if s.get(k) is not None else "")
        return v.split(", ") if mode == "lines" and v else [v]

    w = {}
    for h, k, a, mode in cols:
        w[k] = max([len(h)] + [len(x) for s in summ for x in lines_of(s, k, mode)])
    if levels:
        w["levels"] = min(w["levels"], 24)
    fixed = sum(w[k] for _, k, _, _ in cols if k != "content") \
        + 3 * (len(cols) - 1)
    w["content"] = max(30 if details else 20, min(w["content"], width - fixed))
    rule = "\u2500" * (fixed + w["content"])
    just = lambda v, k, a: v.ljust(w[k]) if a == "l" else v.rjust(w[k])
    print("   ".join(just(h, k, a) for h, k, a, _ in cols).rstrip())
    print(rule)
    for s in summ:
        cells = {}
        for h, k, a, mode in cols:
            if mode == "wrap":
                cells[k] = textwrap.wrap(str(s.get(k, "")), w[k],
                                         break_on_hyphens=False) or [""]
            else:
                cells[k] = lines_of(s, k, mode)
        for i in range(max(len(v) for v in cells.values())):
            print("   ".join(just(cells[k][i] if i < len(cells[k]) else "",
                                  k, a) for h, k, a, _ in cols).rstrip())
        print(rule)


def print_summary_markdown(summ, counts=True, levels=True, details=False):
    cols = summary_columns(counts, levels, details)
    print("| " + " | ".join(h for h, _, _, _ in cols) + " |")
    print("|" + "|".join("---:" if a == "r" else "---"
                         for _, _, a, _ in cols) + "|")
    for s in summ:
        cells = []
        for h, k, a, mode in cols:
            v = "" if s.get(k) is None else str(s[k]).replace("|", "\\|")
            cells.append(v.replace(", ", "<br>") if mode == "lines" else v)
        print("| " + " | ".join(cells) + " |")


def write_csv(rows, cols, fh):
    wr = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
    wr.writeheader()
    for r in rows:
        wr.writerow({c: r.get(c) for c in cols})


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------
# --------------------------------------------------------------------------
# Watch mode: notify when programs start / complete
# --------------------------------------------------------------------------
DEFAULT_STATE = os.path.join(os.path.expanduser("~"), ".corgisearch_state.json")


def _load_state(path):
    legacy = os.path.join(os.path.expanduser("~"), ".cgi_search_state.json")
    if path == DEFAULT_STATE and not os.path.exists(path) and \
            os.path.exists(legacy):
        path = legacy                    # state from the old cgi_search.py
    try:
        with open(path) as f:
            return json.load(f)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as e:
        print(f"# WARNING: could not read state file {path}: {e}; starting "
              "fresh", file=sys.stderr)
        return None


def _save_state(path, state):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(state, f, indent=1, sort_keys=True)
    os.replace(tmp, path)


def _prog_line(s):
    bits = [f"{s['content']}"]
    if s.get("levels"):
        bits.append(s["levels"])
    bits.append(f"{s['datasets']} datasets")
    if s.get("exposure"):
        bits.append(f"exp {s['exposure']}")
    if s.get("elapsed"):
        bits.append(f"elapsed {s['elapsed']}")
    return f"Program {s['program']}: " + "; ".join(bits)


def watch_programs(rows, state_path, complete_after_h, notify_existing=False,
                   notify_levels=True, greek=True):
    """
    Compare current per-program summaries with the saved state.
    Returns a list of (event, summary_dict, extra_text) and saves new state.

    Events:

    * ``STARTED``: program seen for the first time;
    * ``UPDATE``: new product levels appeared (e.g. L2b, L3);
    * ``COMPLETED``: no new frames for ``complete_after_h`` hours;
    * ``RESUMED``: new data for a program previously marked complete.

    MAST has no 'program complete' flag yet, so completion is inferred from
    the quiet period, measured both from the last frame time and from when
    this watcher last saw the dataset count change (archive ingest lags).
    """
    now = mjd_now()
    state = _load_state(state_path)
    first_run = state is None
    state = state or {"version": 1, "programs": {}}
    progs = state["programs"]
    events = []
    for s in summarize(rows, greek=greek, details=True):
        pid = s["program"]
        last_frame = s["_end"] if s["_end"] != float("-inf") else now
        cur = {"datasets": s["datasets"], "levels": sorted(s["level_counts"]),
               "last_frame_mjd": last_frame, "first_frame_mjd": s["_lo"],
               "content": s["content"]}
        old = progs.get(pid)
        if old is None:
            cur.update(status="active", last_change_mjd=now, first_seen_mjd=now)
            # a program whose data is already old is considered complete
            if (now - last_frame) * 24 >= complete_after_h:
                cur["status"] = "complete"
            if not first_run or notify_existing:
                events.append(("STARTED", s, ""))
                if cur["status"] == "complete":
                    events.append(("COMPLETED", s, ""))
            progs[pid] = cur
            continue
        changed = s["datasets"] != old.get("datasets")
        cur["first_seen_mjd"] = old.get("first_seen_mjd", now)
        cur["last_change_mjd"] = now if changed else old.get("last_change_mjd", now)
        cur["status"] = old.get("status", "active")
        new_lv = sorted(set(cur["levels"]) - set(old.get("levels", [])))
        if changed and cur["status"] == "complete" and \
                last_frame > old.get("last_frame_mjd", 0) + 1e-6:
            cur["status"] = "active"
            events.append(("RESUMED", s, ""))
        if notify_levels and new_lv:
            events.append(("UPDATE", s, "new level(s): " +
                           ", ".join("L" + x for x in new_lv)))
        quiet_data = (now - last_frame) * 24
        quiet_seen = (now - cur["last_change_mjd"]) * 24
        if cur["status"] == "active" and min(quiet_data, quiet_seen) >= \
                complete_after_h:
            cur["status"] = "complete"
            events.append(("COMPLETED", s, ""))
        progs[pid] = cur
    state["last_run_utc"] = mjd_to_iso(now)
    _save_state(state_path, state)
    if first_run and not notify_existing:
        print(f"# First run: recorded {len(progs)} program(s) in {state_path}; "
              "you will be notified of changes from now on "
              "(use --notify-existing to be told about them now).",
              file=sys.stderr)
    return events


def format_events(events):
    order = {"STARTED": 0, "RESUMED": 1, "UPDATE": 2, "COMPLETED": 3}
    events = sorted(events, key=lambda e: (order[e[0]], e[1]["program"]))
    lines = []
    for ev, s, extra in events:
        line = f"[{ev}] " + _prog_line(s)
        if s.get("start_utc"):
            line += f"; started {s['start_utc']} UTC"
        if extra:
            line += f"; {extra}"
        lines.append(line)
    title = ", ".join(sorted({f"{e[0].lower()} {e[1]['program']}"
                              for e in events}))
    return "Roman CGI: " + title, "\n".join(lines)


def notify_macos(title, body):
    import subprocess
    esc = lambda t: t.replace("\\", "\\\\").replace('"', '\\"')
    short = body if len(body) < 230 else body[:227] + "..."
    script = (f'display notification "{esc(short)}" with title '
              f'"{esc(title[:100])}" sound name "Glass"')
    subprocess.run(["osascript", "-e", script], check=False)


def notify_ntfy(topic, title, body):
    """Push to a phone via ntfy (https://ntfy.sh, free app; topic = secret
    name you choose). topic may be a full URL for a self-hosted server."""
    url = topic if topic.startswith("http") else "https://ntfy.sh/" + topic
    req = urllib.request.Request(url, data=body.encode(), headers={
        "Title": title.encode("ascii", "replace").decode()[:200],
        "Tags": "telescope", "User-Agent": USER_AGENT})
    urllib.request.urlopen(req, timeout=20).read()


def _smtp_password():
    pw = os.environ.get("CGI_SMTP_PASSWORD")
    if pw:
        return pw
    if sys.platform == "darwin":        # macOS Keychain, service corgimast_smtp
        import subprocess
        r = subprocess.run(["security", "find-generic-password", "-s",
                            "corgimast_smtp", "-w"],
                           capture_output=True, text=True)
        if r.returncode == 0:
            return r.stdout.strip()
    return None


def notify_email(to_addr, title, body):
    """SMTP settings from environment:
       CGI_SMTP_HOST (default smtp.gmail.com), CGI_SMTP_PORT (587),
       CGI_SMTP_USER, CGI_SMTP_PASSWORD (or macOS Keychain item
       'corgimast_smtp'), CGI_MAIL_FROM (defaults to CGI_SMTP_USER)."""
    import smtplib
    import ssl
    from email.message import EmailMessage
    host = os.environ.get("CGI_SMTP_HOST", "smtp.gmail.com")
    port = int(os.environ.get("CGI_SMTP_PORT", "587"))
    user = os.environ.get("CGI_SMTP_USER")
    pw = _smtp_password()
    if not os.environ.get("CGI_SMTP_HOST") and not (user and pw):
        raise RuntimeError(
            "no SMTP server configured. Either use --notify mailapp:ADDRESS "
            "(sends through the macOS Mail app, no password needed), or set "
            "CGI_SMTP_HOST / CGI_SMTP_USER and store the password with: "
            "security add-generic-password -s corgimast_smtp -a \"$USER\" -w")
    if user and not pw:
        raise RuntimeError(
            f"CGI_SMTP_USER is set but no password was found for {user}: set "
            "CGI_SMTP_PASSWORD or add a Keychain item named corgimast_smtp")
    msg = EmailMessage()
    msg["Subject"] = title
    msg["From"] = os.environ.get("CGI_MAIL_FROM", user or to_addr)
    msg["To"] = to_addr
    msg.set_content(body + "\n\n-- corgisearch --watch\n"
                    "MAST CGI search: https://mast.stsci.edu/search/ui/#/roman_cgi\n")
    ctx = ssl.create_default_context()
    if port == 465:
        with smtplib.SMTP_SSL(host, port, context=ctx, timeout=30) as s:
            if user and pw:
                s.login(user, pw)
            s.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=30) as s:
            s.starttls(context=ctx)
            if user and pw:
                s.login(user, pw)
            s.send_message(msg)


def notify_mailapp(to_addr, title, body):
    """Send an email through the macOS Mail app, using whatever account is
    already set up there (no SMTP settings or passwords needed). The first
    time, macOS asks to allow Terminal/Python to control Mail."""
    import subprocess
    if sys.platform != "darwin":
        raise RuntimeError("mailapp: only available on macOS")
    esc = lambda t: t.replace("\\", "\\\\").replace('"', '\\"')
    body = body + "\n\n-- corgisearch --watch\n" \
        "MAST CGI search: https://mast.stsci.edu/search/ui/#/roman_cgi\n"
    script = f'''
tell application "Mail"
    set m to make new outgoing message with properties {{subject:"{esc(title)}", content:"{esc(body)}", visible:false}}
    tell m to make new to recipient at end of to recipients with properties {{address:"{esc(to_addr)}"}}
    send m
end tell'''
    r = subprocess.run(["osascript", "-e", script], capture_output=True,
                       text=True, timeout=120)
    if r.returncode != 0:
        raise RuntimeError("Mail app: " + (r.stderr.strip() or "failed"))


def send_notifications(args, title, body):
    targets = args.notify or []
    for t in targets:
        kind, _, val = t.partition(":")
        try:
            if kind == "macos":
                notify_macos(title, body)
            elif kind == "ntfy":
                notify_ntfy(val, title, body)
            elif kind == "email":
                notify_email(val, title, body)
            elif kind == "mailapp":
                notify_mailapp(val, title, body)
            else:
                print(f"# unknown --notify target '{t}'", file=sys.stderr)
                continue
            print(f"# notified via {kind}", file=sys.stderr)
        except Exception as e:  # keep going with the other channels
            print(f"# WARNING: {kind} notification failed: {e}",
                  file=sys.stderr)


def print_launchd(argv, minutes):
    """Print a macOS LaunchAgent plist that runs this command periodically."""
    from xml.sax.saxutils import escape
    script = os.path.abspath(sys.argv[0])
    drop = {"--print-launchd"}
    args, skip = [], False
    for a in argv:
        if skip:
            skip = False
            continue
        if a in drop:
            skip = True
            continue
        if a.startswith("--print-launchd="):
            continue
        args.append(a)
    prog = [sys.executable, script] + args
    log = os.path.join(os.path.expanduser("~"), "Library", "Logs",
                       "corgisearch.log")
    env = {k: os.environ[k] for k in ("CGI_SMTP_HOST", "CGI_SMTP_PORT",
                                      "CGI_SMTP_USER", "CGI_MAIL_FROM",
                                      "MAST_API_TOKEN", "CGI_SEARCH_RESOLVERS")
           if os.environ.get(k)}
    envxml = "".join(f"\n      <key>{escape(k)}</key><string>{escape(v)}</string>"
                     for k, v in env.items())
    print(f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>io.github.juliengirard.corgimast.watch</string>
  <key>ProgramArguments</key>
  <array>
{chr(10).join(f"    <string>{escape(a)}</string>" for a in prog)}
  </array>
  <key>StartInterval</key><integer>{int(minutes) * 60}</integer>
  <key>RunAtLoad</key><true/>
  <key>StandardOutPath</key><string>{escape(log)}</string>
  <key>StandardErrorPath</key><string>{escape(log)}</string>
  <key>EnvironmentVariables</key>
  <dict>
      <key>PATH</key><string>/usr/bin:/bin:/usr/sbin:/sbin</string>{envxml}
  </dict>
</dict>
</plist>""")


def build_parser():
    p = argparse.ArgumentParser(
        prog="corgisearch",
        description="Search MAST for Roman Coronagraph (CGI) datasets.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="examples:" + __doc__.split("Examples:")[1].split("Only the")[0],
    )
    f = p.add_argument_group("filters (ANDed together)")
    f.add_argument("-d", "--days", type=float,
                   help="look back this many days from now (visit start time)")
    f.add_argument("-t", "--target",
                   help="target name, resolved by SIMBAD (e.g. '42 Peg')")
    f.add_argument("-r", "--radius", type=float, default=60.0,
                   help="match radius around the target in arcsec "
                        "(default: 60)")
    f.add_argument("--resolver", action="append", metavar="URL",
                   help="SIMBAD resolver URL(s) to try instead of the "
                        "built-in list: '.../simbad/sim-tap', "
                        "'.../simbad/sim-script' or '.../nph-sesame/-oxI/S?'"
                        "; repeatable. Default: CfA mirror, then CDS. "
                        "Also $CGI_SEARCH_RESOLVERS")
    f.add_argument("-p", "--program", type=int,
                   help="Roman program (proposal) ID number, e.g. 1159")
    f.add_argument("-l", "--level", type=norm_level, action="append",
                   metavar="LEVEL",
                   help="only datasets that contain this product level "
                        "(1, 2a, 2b, 3, 4; 'L2b' also OK; repeat or comma-"
                        "separate). Also limits --products/--download to "
                        "these levels unless -P is given")
    f.add_argument("--public-only", action="store_true",
                   help="only datasets with access == PUBLIC")
    f.add_argument("--condition", action="append", default=[],
                   metavar="COL=VALUE",
                   help="extra raw API condition, e.g. vistype=CGIVST_CAL "
                        "or exposure_time='>=10' (repeatable)")

    o = p.add_argument_group("output")
    o.add_argument("-f", "--format",
                   choices=["table", "csv", "json", "markdown"],
                   default="table",
                   help="output format (markdown applies to --summary)")
    o.add_argument("-s", "--summary", action="store_true",
                   help="one row per program: targets, visit types, setups "
                        "and date range")
    o.add_argument("--details", action="store_true",
                   help="with --summary, add start date/time (UTC), elapsed "
                        "time (first frame start to last frame end), total "
                        "exposure time, and one column per mechanism: "
                        "SPAM, FPAM, LSAM, FSAM, CFAM, DPAM")
    o.add_argument("--no-levels", action="store_true",
                   help="with --summary, omit the Levels column")
    o.add_argument("--no-counts", action="store_true",
                   help="with --summary, omit the Datasets column")
    o.add_argument("--no-merge", action="store_true",
                   help="with --summary, don't merge programs whose content "
                        "is identical (e.g. '1119 / 1120')")
    o.add_argument("--no-greek", action="store_true",
                   help="with --summary, keep 'bet Car' instead of 'β Car'")
    o.add_argument("--width", type=int,
                   help="with --summary table output, total width in chars")
    o.add_argument("-c", "--columns",
                   help="comma-separated columns to return "
                        f"(default: {','.join(DEFAULT_COLS)})")
    o.add_argument("-n", "--max-results", type=int,
                   help="stop after this many rows")
    o.add_argument("--count", action="store_true",
                   help="only print the number of matching datasets")
    o.add_argument("-P", "--product-level", type=norm_level,
                   action="append", metavar="LEVEL",
                   help="list/download only files of these levels, e.g. "
                        "-P l2b -P l4 or -P l2b,l4. Implies --products "
                        "unless --download/--summary/--count is given")
    o.add_argument("--products", action="store_true",
                   help="list the files (products) for each matching dataset")
    o.add_argument("--download", metavar="DIR",
                   help="download the products of matching datasets into "
                        "DIR/<program>/ (e.g. DIR/1137/)")
    o.add_argument("--no-progress", action="store_true",
                   help="with --download, no progress bar (one line per file)")
    o.add_argument("--flat", action="store_true",
                   help="with --download, put all files directly in DIR "
                        "instead of one subfolder per program")
    o.add_argument("--list-columns", action="store_true",
                   help="print all searchable CGI columns and exit")

    w = p.add_argument_group("watch / notifications")
    w.add_argument("--watch", action="store_true",
                   help="compare with the last run and report programs that "
                        "STARTED, gained new product levels, or COMPLETED; "
                        "meant to be run periodically (see --print-launchd)")
    w.add_argument("--notify", action="append", metavar="TARGET",
                   help="where to send --watch alerts (repeatable): 'macos' "
                        "(Notification Center), 'mailapp:you@host' (email "
                        "sent by the macOS Mail app, no setup), "
                        "'email:you@host' (SMTP via CGI_SMTP_* env vars), 'ntfy:TOPIC' (phone push via "
                        "the ntfy app). Alerts are always printed too")
    w.add_argument("--complete-after", type=float, default=12, metavar="HOURS",
                   help="consider a program complete after this many hours "
                        "without new frames (default: 12)")
    w.add_argument("--state-file", default=DEFAULT_STATE,
                   help=f"where --watch remembers programs (default: "
                        f"{DEFAULT_STATE})")
    w.add_argument("--notify-existing", action="store_true",
                   help="on the first --watch run, also alert for programs "
                        "already in the archive")
    w.add_argument("--no-level-alerts", action="store_true",
                   help="don't alert when new product levels appear")
    w.add_argument("--test-notify", action="store_true",
                   help="send a test message to the --notify targets and exit")
    w.add_argument("--print-launchd", type=int, metavar="MINUTES",
                   help="print a macOS LaunchAgent plist that runs this same "
                        "command every MINUTES, then exit")

    m = p.add_argument_group("misc")
    m.add_argument("--token", default=os.environ.get("MAST_API_TOKEN"),
                   help="MAST API token for exclusive-access data "
                        "(default: $MAST_API_TOKEN)")
    m.add_argument("--dry-run", action="store_true",
                   help="print the API request(s) without sending them")
    m.add_argument("-v", "--verbose", action="store_true")
    m.add_argument("--version", action="version",
                   version=f"%(prog)s {__version__}")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.print_launchd:
        print_launchd(sys.argv[1:] if argv is None else argv, args.print_launchd)
        return
    if args.test_notify:
        send_notifications(args, "Roman CGI: test notification",
                           "If you can read this, corgisearch --watch "
                           "notifications work.")
        return
    if args.watch and args.days is None:
        args.days = 7          # look-back window for watching
    flat = lambda xs: list(dict.fromkeys(v for x in (xs or []) for v in x))
    args.level = flat(args.level)
    args.product_level = flat(args.product_level)
    file_levels = args.product_level or args.level
    if args.product_level and not (args.download or args.summary or args.count):
        args.products = True

    if args.list_columns:
        cols = http_json(MAST + "/search/util/api/v0.1/column_list"
                         "?mission=roman_cgi", token=args.token)
        for c in cols:
            if c.get("queryable") == "yes":
                print(f"{c['column_name']:32s} {c.get('qual_type', ''):9s} "
                      f"{c.get('field_name', '')}")
        return

    if args.days is None and args.target is None and args.program is None \
            and not args.condition:
        print("# No --days/--target/--program given: searching ALL CGI data "
              "(this can be large; consider -n).", file=sys.stderr)

    # ---- base conditions ------------------------------------------------
    base = []
    if args.days is not None:
        start = mjd_now() - args.days
        base.append({"visit_start_time_mjd": f">={start:.6f}"})
        print(f"# Since {mjd_to_iso(start)} UTC (MJD {start:.4f})",
              file=sys.stderr)
    if args.program is not None:
        base.append({"program": str(args.program)})
    # only fetch datasets that contain the wanted level(s)
    ds_levels = args.level or args.product_level
    if ds_levels:
        base.append({"productLevel": ",".join(ds_levels)})
    if args.public_only:
        base.append({"access": "PUBLIC"})
    for c in args.condition:
        if "=" not in c:
            sys.exit(f"ERROR: --condition must be COL=VALUE, got '{c}'")
        k, v = c.split("=", 1)
        base.append({k.strip(): v.strip()})

    cols = args.columns.split(",") if args.columns else list(DEFAULT_COLS)
    need = set(cols) | {"fileSetName", "productLevel"}
    if args.summary or args.watch:
        need |= set(SUMMARY_COLS)
    if args.target:
        need |= {"ra_ref", "dec_ref", "target_name"}
    select = list(dict.fromkeys(cols + sorted(need - set(cols))))

    # ---- target: SIMBAD -> coordinate box -> exact separation ---------------
    if args.target:
        urls = args.resolver or (
            [os.environ["CGI_SEARCH_RESOLVERS"]]
            if os.environ.get("CGI_SEARCH_RESOLVERS") else None)
        tgt = resolve_simbad(args.target,
                             parse_resolvers(urls) if urls else None,
                             verbose=args.verbose)
        print(f"# SIMBAD: '{tgt['name']}' -> {tgt['main_id']}  "
              f"RA={tgt['ra']:.6f} Dec={tgt['dec']:.6f}  "
              f"(radius {args.radius:g}\", via {tgt['server']})",
              file=sys.stderr)
        rows, seen = [], set()
        for box in coord_box_conditions(tgt["ra"], tgt["dec"], args.radius):
            for r in search(base + box, select, None, args.token,
                            args.dry_run, args.verbose):
                key = (r.get("fileSetName"), r.get("productLevel"))
                if key in seen or r.get("ra_ref") is None:
                    continue
                sep = ang_sep_arcsec(tgt["ra"], tgt["dec"],
                                     r["ra_ref"], r["dec_ref"])
                if sep <= args.radius:
                    r["sep_arcsec"] = round(sep, 2)
                    rows.append(r)
                    seen.add(key)
        if args.dry_run:
            return
        rows.sort(key=lambda r: (-(r.get("visit_start_time_mjd") or 0),
                                 r.get("fileSetName") or ""))
        if args.max_results:
            rows = rows[:args.max_results]
        if "sep_arcsec" not in cols:
            cols.append("sep_arcsec")
    else:
        if args.count and not args.dry_run:
            res = http_json(SEARCH_URL, {"conditions": base,
                                         "count_only": True}, token=args.token)
            print(res.get("totalResults", 0))
            return
        rows = search(base, select, args.max_results, args.token,
                      args.dry_run, args.verbose)
        if args.dry_run:
            return

    # ---- output ---------------------------------------------------------
    if args.count:
        print(len(rows))
        return

    print(f"# {len(rows)} dataset(s) found", file=sys.stderr)

    if args.watch:
        events = watch_programs(rows, args.state_file, args.complete_after,
                                args.notify_existing,
                                not args.no_level_alerts, not args.no_greek)
        stamp = mjd_to_iso(mjd_now())
        if not events:
            print(f"{stamp} no changes ({len(rows)} datasets checked)")
            return
        title, body = format_events(events)
        print(f"{stamp} {title}\n{body}")
        send_notifications(args, title, body)
        return

    if args.summary:
        det = args.details
        summ = summarize(rows, greek=not args.no_greek, details=det)
        if not args.no_merge:
            summ = merge_identical(summ, details=det)
        counts, lv = not args.no_counts, not args.no_levels
        if args.format == "json":
            json.dump([{k: v for k, v in s.items() if not k.startswith("_")}
                       for s in summ], sys.stdout, indent=2)
            print()
        elif args.format == "csv":
            ccols = ["program", "content", "levels", "datasets"]
            if det:
                ccols += ["start_utc", "elapsed_s", "exposure_s"] + \
                         [h.lower() for h, _, _ in PAMS]
            write_csv(summ, ccols + ["first_utc", "last_utc", "targets"],
                      sys.stdout)
        elif args.format == "markdown":
            print_summary_markdown(summ, counts, lv, det)
        elif summ:
            print_summary_table(summ, args.width, counts, lv, det)
        return

    if args.products or args.download:
        ids = list(dict.fromkeys(r["fileSetName"] for r in rows))
        prods = list_products(ids, token=args.token) if ids else []
        for p in prods:
            p["level"] = "L" + product_level(p)
        if file_levels:   # products endpoint returns every level of a dataset
            want = set(file_levels)
            prods = [p for p in prods if product_level(p) in want]
            print(f"# {len(prods)} file(s) at level(s) "
                  + ", ".join("L" + x for x in file_levels), file=sys.stderr)
        if args.format == "json":
            json.dump(prods, sys.stdout, indent=2)
            print()
        else:
            pcols = ["filename", "level", "access", "size", "filters"]
            if args.format == "csv":
                write_csv(prods, pcols, sys.stdout)
            else:
                print_table(prods, pcols)
        if args.download:
            tot = sum(p.get("size") or 0 for p in prods)
            print(f"# Downloading {len(prods)} file(s), "
                  f"{tot / 1e6:.1f} MB -> {args.download}", file=sys.stderr)
            program_of = {r.get("fileSetName"): r.get("program")
                          for r in rows}
            ok, dirs = 0, set()
            bar = None if args.no_progress else Progress(len(prods), tot)
            try:
                for p in prods:
                    d = args.download if args.flat else \
                        program_dir(args.download, p, program_of)
                    dirs.add(d)
                    ok += bool(download(p, d, token=args.token, progress=bar))
            finally:
                if bar:
                    bar.close()
            where = ", ".join(sorted(dirs)) if len(dirs) <= 5 else \
                f"{len(dirs)} program folders under {args.download}"
            print(f"# {ok}/{len(prods)} file(s) in {where}", file=sys.stderr)
            if ok < len(prods):
                sys.exit(1)
        return

    if args.format == "json":
        json.dump(rows, sys.stdout, indent=2)
        print()
    elif args.format == "csv":
        write_csv(rows, cols, sys.stdout)
    else:
        print_table(rows, cols)


def cli():
    """Console-script entry point (``corgisearch``)."""
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":
    cli()

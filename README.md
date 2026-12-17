<p align="center">
  <img src="docs/_static/corgimast_banner.png" alt="CorgiMast" width="560">
</p>

# CorgiMast

**Find, summarize, monitor and download Roman Coronagraph Instrument (CGI) data
from [MAST](https://archive.stsci.edu/).**

CorgiMast provides `corgisearch`, a command-line tool built on the
[MAST Roman CGI Search API](https://mast.stsci.edu/search/docs/?urls.primaryName=roman_cgi_api).
It uses only the Python standard library.

📖 Documentation: <https://corgimast.readthedocs.io>

## Features

- Search CGI datasets by **look-back time** (`--days`), **target** (resolved
  with SIMBAD, using the CfA mirror first, then CDS) or **program ID**.
- **Per-program summaries** (`--summary`): targets, visit types, instrument
  setup, product levels (L1–L4) and dates. `--details` adds start time,
  elapsed and exposure time, plus one column for each mechanism (SPAM, FPAM,
  LSAM, FSAM, CFAM, DPAM).
- **List or download only the product levels you want** (`-P l2b,l3`).
- **Watch mode** (`--watch`): alerts when a program starts, gains new product
  levels or completes. Alerts go to macOS notifications, email (Mail app or
  SMTP) or phone push via [ntfy](https://ntfy.sh). Includes a launchd helper
  to run it on a schedule.
- Output as tables, Markdown, CSV or JSON.

## Install

```bash
pip install git+https://github.com/juliengirard/CorgiMast.git
# or, from a checkout:
pip install .
```

You can also run it from a checkout without installing: `python corgisearch.py ...`

## Quick start

```bash
corgisearch --days 7 --summary                 # what came in this week
corgisearch --days 14 --summary --details      # + times and mechanism positions
corgisearch -t "bet Car" --days 30             # datasets on a target
corgisearch -p 1163 -P l3                      # list only the L3 files
corgisearch -p 1163 -P l2b,l3 --download ./data
corgisearch --watch --notify macos --notify mailapp:you@example.org
```

Run `corgisearch -h` for all options.

## Acknowledgments

- Data and search services: the **Mikulski Archive for Space Telescopes
  (MAST)** at the Space Telescope Science Institute, via the
  [Roman CGI Search API](https://mast.stsci.edu/search/docs/?urls.primaryName=roman_cgi_api).
  If you publish results based on MAST data, please follow MAST's
  [data-use and acknowledgment guidelines](https://archive.stsci.edu/publishing/mission-acknowledgements).
- Target name resolution: the **SIMBAD** database, operated at CDS,
  Strasbourg, France, accessed through its CfA (Harvard) mirror and CDS.
- The CorgiMast logo is an original drawing inspired by the
  [corgidrp](https://github.com/roman-corgi/corgidrp) corgi, MAST (the
  archive "cloud") and the Roman Space Telescope. It contains no third-party
  logos.
- CorgiMast was developed with the assistance of **Claude** (Anthropic), an AI
  model. All code was reviewed, tested and is maintained by the authors.

CorgiMast is not an official STScI or NASA product.

## License

BSD 3-Clause, see [LICENSE](LICENSE).

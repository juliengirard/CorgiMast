Changelog
=========

0.1.0 (unreleased)
------------------

First release. The tool was previously distributed as the single file
``cgi_search.py``.

* ``corgisearch`` command-line tool: search by ``--days``, ``--target``
  (SIMBAD) or ``--program``.
* ``--summary`` / ``--details`` per-program reports (table, Markdown, CSV,
  JSON).
* Product-level selection for listing and downloading (``-l``, ``-P``).
* ``--watch`` mode with macOS, Mail-app, SMTP and ntfy notifications, plus a
  launchd helper (``--print-launchd``).
* SIMBAD name resolution through the CfA mirror (TAP, then script interface),
  then CDS, then Sesame.
* Downloads fetch the pre-signed cloud URL from ``get_product_dl_info``
  without MAST headers. Before, a set MAST token was forwarded to S3, which
  answered HTTP 400. Failed downloads now show the S3 error code, are retried
  with a fresh URL, and partial files are removed. The explicit ``:443`` in
  MAST's pre-signed URLs is dropped so that S3 signatures match.
* Download progress bar: files done/remaining, data, speed, ETA and the
  current file (``--no-progress`` to disable).
* Existing files are re-downloaded only if they are smaller than the archive
  copy (partial or aborted downloads).
* ``--download DIR`` saves files in ``DIR/<program>/`` (``--flat`` for one
  folder).
* Watch state moved to ``~/.corgisearch_state.json``. An existing
  ``~/.cgi_search_state.json`` is still read.

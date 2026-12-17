Python API
==========

``corgisearch`` is designed as a command-line tool, but its functions can be
imported. They are not a stable API yet.

.. code-block:: python

   from corgimast import corgisearch as cs

   rows = cs.search([{"program": "1163"}], cs.DEFAULT_COLS + cs.SUMMARY_COLS)
   for s in cs.summarize(rows, details=True):
       print(s["program"], s["start_utc"], s["exposure"], s["levels"])

.. automodule:: corgimast.corgisearch
   :members: search, list_products, download, resolve_simbad, summarize,
             merge_identical, watch_programs, norm_level, coord_box_conditions,
             ang_sep_arcsec

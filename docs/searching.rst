Searching for CGI data
======================

Each filter narrows the search, and you can combine them freely.

By date
-------

``--days N`` returns datasets whose visit started in the last *N* days
(``visit_start_time_mjd``):

.. code-block:: console

   $ corgisearch --days 7

By target
---------

``--target`` (``-t``) takes any name SIMBAD understands, e.g. ``"bet Car"``,
``"* bet Car"``, ``"HD 80007"`` or ``"42 Peg"``:

.. code-block:: console

   $ corgisearch -t "bet Car" --days 30
   $ corgisearch -t "HD 80007" --radius 30     # match radius in arcsec (default 60)

The name is resolved to coordinates with SIMBAD (see :ref:`resolvers`).
CorgiMast then asks MAST for datasets whose pointing (``ra_ref``/``dec_ref``)
falls in a small box around the target, and keeps those within ``--radius``.
A resolver line on stderr shows which server answered.

.. note::

   MAST's own cone search does not return CGI data at the moment (the
   footprints are empty), so CorgiMast filters on pointing coordinates
   instead. Calibration frames without coordinates (e.g. darks) are not
   matched by ``--target``. Use ``--program`` for those.

By program
----------

.. code-block:: console

   $ corgisearch --program 1159

Other filters
-------------

* ``--level / -l``: only datasets that contain a given product level.
* ``--public-only``: only datasets with ``access == PUBLIC``.
* ``--condition COL=VALUE``: any searchable MAST column, e.g.
  ``--condition vistype=CGIVST_TDD_OBS`` or ``--condition "exposure_time=>=60"``.
  ``corgisearch --list-columns`` prints the searchable columns.

Output
------

``-f table`` (the default), ``-f csv`` or ``-f json``. Use ``--columns`` to
choose columns, ``-n`` to limit the number of rows, ``--count`` to get only
the number of matches, and ``--dry-run`` to print the API request without
sending it.

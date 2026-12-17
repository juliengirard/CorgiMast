Product levels and downloads
============================

Each CGI dataset (``cgi_<VisitID>_<timestamp>``) groups the product levels
processed so far:

=====  ==============================================================
Level  Content
=====  ==============================================================
L1     raw images with engineering telemetry and metadata headers
L2a    calibrated (dark, cosmic rays, bad pixels), not co-added
L2b    calibrated, co-added by pointing/chop/roll/polarizer
L3     photometrically, astrometrically and wavelength calibrated
L4     PSF-subtracted and/or spectrally extracted
=====  ==============================================================

See the `CGI Science Data Products in MAST
<https://outerspace.stsci.edu/spaces/Roman/pages/473858412/CGI+Science+Data+Products+in+MAST>`_
page for definitions.

Listing files
-------------

.. code-block:: console

   $ corgisearch -p 1163 --products        # all files of the matching datasets
   $ corgisearch -p 1163 -P l3             # only the L3 files

``-P`` / ``--product-level`` accepts ``l2b``, ``L2b`` or ``2b``. You can
repeat it or comma-separate values (``-P l2b,l4``). It also limits the search
to datasets that contain those levels.

``-l`` / ``--level`` chooses which *datasets* match. Without ``-P``, it also
limits the files to those levels.

Downloading
-----------

.. code-block:: console

   $ corgisearch -p 1163 -P l2b,l3 --download ./data

A progress bar shows files done and remaining, data transferred, speed and
the estimated time left::

   [##########....................] 211/634 files, 423 left | 1.12 GB/3.36 GB | 11.7 MB/s | ETA 3:11 | …20261206t0035287_l1_.fits 58%

When the output is not a terminal (e.g. a log file) or with ``--no-progress``,
one ``[n/total]`` line is printed per file instead.

Files go into one subfolder per program, e.g. ``./data/1163/``. Use
``--flat`` to put them all directly in ``./data``.
Files that already exist locally are skipped, unless they are smaller than
the archive copy (a partial or aborted download), in which case they are
downloaded again. For each file,
``corgisearch`` asks MAST (``/get_product_dl_info``) for a short-lived
download link, usually a pre-signed cloud-storage URL, and fetches it directly.
Failed files are listed with the server's error and the command exits with a
non-zero status. Exclusive-access files need ``--token`` (see
:doc:`installation`).

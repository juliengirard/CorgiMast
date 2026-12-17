Program summaries
=================

``--summary`` (``-s``) gives one row per program:

.. code-block:: text

   $ corgisearch --days 14 --summary
   Program       Content                                              Levels                    Datasets
   ─────────────────────────────────────────────────────────────────────────────────────────────────────
   1119 / 1120   11 UMi, science obs, HLC12_C2R5/NFOV in 1F (4 Dec)   L1, L2a (104), L2b (74)        148
   ─────────────────────────────────────────────────────────────────────────────────────────────────────
   1121          β Car, PSF reference, science obs, HLC12_C2R5/NFOV   L1                              44
                 in 1F (4 Dec)

Content
   Built from MAST metadata: targets (with Bayer names in Greek, e.g. β Car),
   PSF-reference flags, visit types, the focal-plane mask, Lyot stop and
   filters used, and the date range in UTC.

Levels
   The product levels present. A level without a number is available for
   every dataset of the program. ``L2a (104)`` means 104 datasets have reached
   L2a so far.

Merging
   Programs with identical content are merged into one row, e.g.
   ``1119 / 1120``. Use ``--no-merge`` to keep them separate.

Details
-------

``--details`` adds timing and one column per mechanism:

.. code-block:: text

   $ corgisearch --days 14 --summary --details
   Program  Content                     Levels  Start (UTC)       Elapsed     Exposure    SPAM  FPAM        LSAM  FSAM  CFAM  DPAM     Datasets
   1125     TYC 4226-1867-1, core       L1      2026-12-05 08:44  1h 07m 54s     24m 10s  OPEN  HLC12_C2R5  NFOV  R1C1  1A    IMAGING       365
            throughput calibration                                                              OPEN_12     OPEN  OPEN        PUPIL
            (5 Dec)

``Start (UTC)``
   Start of the first frame.
``Elapsed``
   From the start of the first frame to the end of the last frame.
``Exposure``
   Sum of ``exposure_time`` over all frames.

Mechanism columns
   Every position used, most-used first:

   ======  ============================================  ==========================================
   Column  Mechanism                                     Holds
   ======  ============================================  ==========================================
   SPAM    Shaped Pupil Alignment Mechanism              shaped pupil masks
   FPAM    Focal Plane Alignment Mechanism               focal plane masks
   LSAM    Lyot Stop Alignment Mechanism                 Lyot stops
   FSAM    Field Stop Alignment Mechanism                field stops
   CFAM    Color Filter Alignment Mechanism              color filters
   DPAM    Dispersion/Polarization Alignment Mechanism   prisms, lenses and polarization optics
   ======  ============================================  ==========================================

When a merged row such as ``1119 / 1120`` has an elapsed time, it includes the
gap between the two programs.

Formats and options
-------------------

* ``-f markdown``: a Markdown table; multiple mechanism positions are
  separated by ``<br>``.
* ``-f csv`` / ``-f json``: include ``elapsed_s``, ``exposure_s``,
  ``first_utc``, ``last_utc`` and the per-mechanism fields.
* ``--no-levels``, ``--no-counts``, ``--no-greek``, ``--width N``.

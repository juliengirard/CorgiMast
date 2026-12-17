How it works
============

MAST Roman CGI Search API
-------------------------

CorgiMast calls the `Roman CGI Search API
<https://mast.stsci.edu/search/docs/?urls.primaryName=roman_cgi_api>`_, the
same service behind the `CGI Search form
<https://mast.stsci.edu/search/ui/#/roman_cgi>`_ and Astroquery's
``MastMissions(mission="roman_cgi")``:

==============================================================  ======================================
Endpoint                                                        Used for
==============================================================  ======================================
``POST /search/roman_cgi/api/v0.1/search``                      metadata search (paged, 5000 rows)
``POST /search/roman_cgi/api/v0.1/post_list_products``          files of each dataset
``GET /search/roman_cgi/api/v0.1/retrieve_product``             downloads
``GET /search/util/api/v0.1/column_list?mission=roman_cgi``     ``--list-columns``
==============================================================  ======================================

Searches send ``conditions`` such as
``{"visit_start_time_mjd": ">=61380"}``, ``{"program": "1159"}``,
``{"productLevel": "2b,3"}`` and coordinate ranges like
``{"ra_ref": "138.25..138.35"}``. ``--dry-run`` prints the exact request.

Main metadata columns
---------------------

``fileSetName`` (dataset ID), ``productLevel`` (e.g. ``"1, 2a, 2b"``),
``program``, ``target_name``, ``ra_ref``/``dec_ref``,
``visit_start_time_mjd``/``visit_end_time_mjd``, ``exposure_time``,
``vistype``, ``psfref``, ``access`` and the mechanism positions
``spamname``, ``fpamname``, ``lsamname``, ``fsamname``, ``cfamname`` and
``dpamname``.

.. _resolvers:

SIMBAD name resolution
----------------------

Names given to ``--target`` are resolved by SIMBAD. Servers are tried in
order until one answers:

#. CfA (Harvard) mirror, TAP: ``https://simbad.cfa.harvard.edu/simbad/sim-tap``
#. CfA mirror, script interface: ``…/simbad/sim-script``
#. CDS (Strasbourg), TAP, then script interface: ``https://simbad.cds.unistra.fr/simbad/…``
#. Sesame on the CfA mirror and at CDS.

If a server is unreachable, its remaining services are skipped. If SIMBAD
reports the name as unknown, the search stops immediately. To use other
servers, pass ``--resolver URL`` (repeatable) or set ``CGI_SEARCH_RESOLVERS``
(comma-separated); the type is detected from ``sim-tap``, ``sim-script`` or
``sesame`` in the URL.

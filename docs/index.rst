CorgiMast
=========

.. image:: _static/corgimast_logo.png
   :alt: CorgiMast logo
   :width: 240px
   :align: center

**Find, summarize, monitor and download Roman Coronagraph Instrument (CGI)
data from MAST.**

CorgiMast provides ``corgisearch``, a command-line tool built on the
`MAST Roman CGI Search API
<https://mast.stsci.edu/search/docs/?urls.primaryName=roman_cgi_api>`_. It
needs nothing beyond the Python standard library.

.. code-block:: console

   $ corgisearch --days 7 --summary
   $ corgisearch -t "bet Car" --days 30 --summary --details
   $ corgisearch -p 1163 -P l2b,l3 --download ./data
   $ corgisearch --watch --notify macos --notify mailapp:you@example.org

.. toctree::
   :maxdepth: 2
   :caption: User guide

   installation
   searching
   summaries
   products
   watch

.. toctree::
   :maxdepth: 2
   :caption: Reference

   cli
   how_it_works
   api

.. toctree::
   :maxdepth: 1
   :caption: About

   acknowledgments
   changelog

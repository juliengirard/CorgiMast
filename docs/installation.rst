Installation
============

CorgiMast needs Python 3.8 or newer and has **no third-party dependencies**.

From GitHub
-----------

.. code-block:: console

   $ pip install git+https://github.com/juliengirard/CorgiMast.git
   $ corgisearch --version

From a checkout
---------------

.. code-block:: console

   $ git clone https://github.com/juliengirard/CorgiMast.git
   $ cd CorgiMast
   $ pip install .            # or: pip install -e ".[test,docs]" for development

You can also run it without installing:

.. code-block:: console

   $ python corgisearch.py --days 7

Network access
--------------

``corgisearch`` needs HTTPS access to:

* ``mast.stsci.edu``, for searching and downloading;
* ``simbad.cfa.harvard.edu`` and/or ``simbad.cds.unistra.fr``, only for
  ``--target`` name resolution (see :ref:`resolvers`).

Exclusive-access data
---------------------

Public data needs no login. For data still in its exclusive-access period,
create a token at https://auth.mast.stsci.edu/token and pass it with
``--token`` or the ``MAST_API_TOKEN`` environment variable.

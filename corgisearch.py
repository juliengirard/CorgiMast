#!/usr/bin/env python3
"""Run corgisearch straight from a CorgiMast checkout, without installing:

    python corgisearch.py --days 7 --summary

After ``pip install .`` the same tool is available as the ``corgisearch``
command. The code lives in src/corgimast/corgisearch.py.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "src"))

from corgimast.corgisearch import cli  # noqa: E402

if __name__ == "__main__":
    cli()

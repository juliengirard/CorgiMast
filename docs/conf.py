"""Sphinx configuration for CorgiMast."""
import os
import sys
from datetime import date

sys.path.insert(0, os.path.abspath("../src"))
from corgimast import __version__  # noqa: E402

project = "CorgiMast"
author = "Julien Girard"
copyright = f"{date.today().year}, {author}"
version = release = __version__

extensions = [
    "sphinx.ext.autodoc",
    "sphinx.ext.napoleon",
    "sphinx.ext.viewcode",
    "sphinxarg.ext",
]
autodoc_member_order = "bysource"

html_theme = "furo"
html_title = f"CorgiMast {release}"
html_static_path = ["_static"]
html_logo = "_static/corgimast_logo.png"
html_favicon = "_static/favicon.png"
html_theme_options = {
    "source_repository": "https://github.com/juliengirard/CorgiMast/",
    "source_branch": "main",
    "source_directory": "docs/",
}
exclude_patterns = ["_build"]

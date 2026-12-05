"""MkDocs hook: tell the templates which package version the site documents.

The version is read from ``src/paretiz_core/__init__.py`` rather than imported, so the site
builds without installing the package. A development or pre-release version switches on the
banner in ``overrides/main.html``; a release version switches it off, with no edit to the site.
"""

from __future__ import annotations

import re
from pathlib import Path


def on_config(config):
    init = Path(config.config_file_path).parent / "src" / "paretiz_core" / "__init__.py"
    found = re.search(r'^__version__\s*=\s*["\']([^"\']+)["\']', init.read_text(encoding="utf-8"),
                      re.M)
    if found is None:
        raise ValueError(f"no __version__ in {init}")
    version = found.group(1)
    config.extra["package_version"] = version
    config.extra["unreleased"] = re.search(r"(dev|a|b|rc)\d*$", version) is not None
    return config

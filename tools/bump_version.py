#!/usr/bin/env python3
"""Bumps the patch number of desktop_pad.__version__ (1.0.2 -> 1.0.3).
The release workflow writes the matching PKGBUILD (pkgver + checksum) itself."""
import os
import re

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
init = os.path.join(ROOT, "desktop_pad", "__init__.py")
s = open(init).read()
major, minor, patch = re.search(r'__version__ = "(\d+)\.(\d+)\.(\d+)"', s).groups()
new = f"{major}.{minor}.{int(patch) + 1}"
open(init, "w").write(re.sub(r'__version__ = "[^"]+"', f'__version__ = "{new}"', s))
print(new)

"""The one place that knows where the project lives.

The repository is about to move to the Junkyard-robotics organisation and may
be renamed. Nothing else in the code base hard-codes a repository or site
address: change the two defaults below (or set the environment variables) and
rebuild.
"""

from __future__ import annotations

import os
from pathlib import Path

#: Source repository. GitHub redirects the old address after a transfer.
REPO_URL = os.environ.get("JUNKYARD_REPO_URL", "https://github.com/suchipizza/Junkyard")

#: Public address of the website, without a trailing slash. Empty means
#: "relative links only", which works on any preview host.
SITE_URL = os.environ.get("JUNKYARD_SITE_URL", "").rstrip("/")

#: Repository root when running from a checkout.
REPO_ROOT = Path(os.environ.get("JUNKYARD_ROOT", Path(__file__).resolve().parents[2]))

MECHANISMS_DIR = "mechanisms"
VOCAB_DIR = "vocab"
DIST_DIR = "dist"

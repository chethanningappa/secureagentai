from __future__ import annotations

import os
import tempfile

os.environ.setdefault("DATA_DIR", tempfile.mkdtemp(prefix="secureshield-test-data-"))
os.environ.setdefault("MODELS_DIR", tempfile.mkdtemp(prefix="secureshield-test-models-"))
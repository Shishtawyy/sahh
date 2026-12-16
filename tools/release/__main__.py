"""Run ``python -m tools.release``."""

import sys

from tools.release.cli import main

sys.exit(main(sys.argv[1:], sys.stdout, sys.stderr))

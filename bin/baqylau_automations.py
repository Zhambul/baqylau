#!/Users/z.yermagambet/code/personal/baqylau/.venv/bin/python
# Copyright (c) 2026 Zhambyl Yermagambet
"""Run the automations, or end the run of one automation."""

import sys
from pathlib import Path

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1]),
)

from dashboard.automation_cli import main

if __name__ == "__main__":
    sys.exit(main())

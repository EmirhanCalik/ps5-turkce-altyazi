"""Entry point for the frozen (PyInstaller) desktop app."""

import multiprocessing
import sys

from altyazi.app import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    sys.exit(main())

#!/usr/bin/env python3
"""Convenience script to run the BC to BuildOps GL account sync."""

import sys
import os

# Add src directory to Python path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from bc_buildops_sync.main import main

if __name__ == "__main__":
    sys.exit(main())
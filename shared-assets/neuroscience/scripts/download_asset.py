"""Acquire one catalog asset and verify its checksum."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from asset import main

if __name__ == '__main__':
    raise SystemExit(main(['download', *sys.argv[1:]]))

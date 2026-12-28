"""Prefer the optional project-local Python without modifying system packages."""
import os
from pathlib import Path
import sys


def select_python():
    env=Path(__file__).resolve().parent/'.runtime'
    executable=env/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
    if executable.is_file() and Path(sys.prefix)!=env:
        os.execv(executable,[str(executable),*sys.argv])

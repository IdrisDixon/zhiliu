"""Set up translation in a project-local environment, leaving system Python alone."""
from pathlib import Path
import hashlib
import os
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parent
ENV=ROOT/'.runtime'
PY=ENV/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
REQUIREMENTS=ROOT/'requirements.txt'
STAMP=ENV/'.zhiliu-version'


def main():
    if not PY.is_file():
        uv=shutil.which('uv')
        if uv:
            subprocess.run([uv,'venv','--python','3.13','--seed',str(ENV)],check=True)
        else:
            subprocess.run([sys.executable,'-m','venv',str(ENV)],check=True)
    digest=hashlib.sha256(REQUIREMENTS.read_bytes()).hexdigest()
    if not STAMP.exists() or STAMP.read_text()!=digest:
        print('正在安装本地翻译组件…',flush=True)
        subprocess.run([str(PY),'-m','pip','install','--disable-pip-version-check','-r',str(REQUIREMENTS)],check=True)
        STAMP.write_text(digest)
    subprocess.run([str(PY),str(ROOT/'translate.py')],check=True)


if __name__=='__main__':
    main()

"""Build The Hearing Brain with the installed macOS TouchDesigner runtime."""
import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic,sleep
from uuid import uuid4

ROOT=Path(__file__).resolve().parent
TOOLS=Path('/Applications/TouchDesigner 2025.33230.app/Contents/MacOS')
BASE=ROOT/'Day18-source.toe'
DEFAULT=ROOT/'Day36-The-Hearing-Brain.toe'


def build(output=DEFAULT,probe=None):
    staged=output.with_name(f'.hearing-brain-build-{uuid4().hex}.toe')
    with TemporaryDirectory(prefix='hearing-brain-builder-') as folder:
        temp=Path(folder)
        seed=temp/'bootstrap.toe'
        done=temp/'status.txt'
        shutil.copy2(BASE,seed)
        subprocess.run([TOOLS/'toeexpand',seed.name],cwd=temp)
        callback=temp/(seed.name+'.dir')/'project1/seeing_brain/eye_refresh.text'
        raw=callback.read_bytes()
        for name in ("ear","assets","scripts","music","pinna"):
            (temp/name).symlink_to(ROOT/name)
        original=raw[27:].decode()
        source=(ROOT/'network.py').read_text()
        wrapper=f"""
def onFrameStart(frame):
    from pathlib import Path
    from traceback import format_exc
    done=Path({str(done)!r})
    if done.exists():
        return
    try:
        install(parent(),{original!r},Path({str(ROOT)!r}),Path({str(staged)!r}),{f'Path({str(probe)!r})' if probe else 'None'})
        done.write_text('OK')
    except Exception:
        done.write_text(format_exc())
"""
        body=(source+wrapper).encode()
        callback.write_bytes(raw[:23]+len(body).to_bytes(4,'big')+body)
        seed.unlink()
        subprocess.run([TOOLS/'toecollapse',seed.name],cwd=temp,check=True)
        with (temp/'build.log').open('wb') as log:
            task=subprocess.Popen([TOOLS/'TouchDesigner',seed],cwd=temp,stdout=log,stderr=subprocess.STDOUT)
            try:
                until=monotonic()+80.
                while not done.exists() and task.poll() is None and monotonic()<until:
                    sleep(.25)
                if not done.exists():
                    raise RuntimeError((temp/'build.log').read_text() or 'The TD build callback did not start.')
                status=done.read_text()
                if status!='OK' or not staged.is_file():
                    raise RuntimeError(status)
                staged.replace(output)
            finally:
                if task.poll() is None:
                    task.terminate()
                    try:
                        task.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        task.kill()
                        task.wait()
                staged.unlink(missing_ok=True)
                staged.with_suffix('.1.toe').unlink(missing_ok=True)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--output',type=Path,default=DEFAULT)
    cli.add_argument('--probe',type=Path)
    args=cli.parse_args()
    build(args.output.resolve(),args.probe.resolve() if args.probe else None)

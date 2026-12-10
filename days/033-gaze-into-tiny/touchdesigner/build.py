"""Build Tiny-Gaze-Live.toe from the installed TouchDesigner on this Mac."""
import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic, sleep

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1] / "022-mri-folio/Day22-MRI-Folio.toe"
TOOLS = Path("/Applications/TouchDesigner 2025.33230.app/Contents/MacOS")


def build(output, probe=None):
    with TemporaryDirectory(prefix="tiny-gaze-td-") as folder:
        temp = Path(folder)
        seed = temp / "bootstrap.toe"
        done = temp / "status.txt"
        staged = temp / "Tiny-Gaze-Live.toe"
        shutil.copy2(BASE, seed)
        subprocess.run([TOOLS / "toeexpand", seed.name], cwd=temp)
        callback = temp / "bootstrap.toe.dir/project1/seeing_brain/refresh.text"
        raw = callback.read_bytes()
        if int.from_bytes(raw[23:27], "big") != len(raw) - 27:
            raise ValueError(f"Unexpected DAT header: {callback}")
        source = (HERE / "network.py").read_text()
        wrapper = f"""
def onFrameStart(frame):
    from pathlib import Path
    from traceback import format_exc
    flag = Path({str(done)!r})
    if flag.exists() or me.fetch("building", False):
        return
    me.store("building", True)
    try:
        install(parent().parent(), Path({str(HERE)!r}), Path({str(staged)!r}), {f'Path({str(probe)!r})' if probe else 'None'})
        flag.write_text("OK")
    except Exception:
        flag.write_text(format_exc())
"""
        body = (source + "\n" + wrapper).encode()
        callback.write_bytes(raw[:23] + len(body).to_bytes(4, "big") + body)
        seed.unlink()
        subprocess.run([TOOLS / "toecollapse", seed.name], cwd=temp, check=True)
        with (temp / "build.log").open("wb") as log:
            task = subprocess.Popen([TOOLS / "TouchDesigner", seed], cwd=temp, stdout=log, stderr=subprocess.STDOUT)
            try:
                deadline = monotonic() + 35
                while not done.exists() and task.poll() is None and monotonic() < deadline:
                    sleep(.25)
                if not done.exists():
                    raise RuntimeError((temp / "build.log").read_text() or "The bootstrap callback did not start.")
                status = done.read_text()
                if status != "OK" or not staged.is_file():
                    raise RuntimeError(status)
                shutil.copy2(staged, output)
            finally:
                if task.poll() is None:
                    task.terminate()
                    try:
                        task.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        task.kill()
                        task.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE / "Day33-Gaze-Into-Tiny.toe")
    parser.add_argument("--probe", type=Path)
    args = parser.parse_args()
    build(args.output.resolve(), args.probe.resolve() if args.probe else None)

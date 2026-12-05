import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).parent
# ponytail: the top folder name and exclude set are fixed constants; add a flag when a second package shape is needed.
TOP = "JobHelper"
SKIP_TOP = {"data", "tests", "samples"}  # api/data is the person's data; tests and samples are dev fixtures


def keep(rel):
    return (rel.parts[0] not in SKIP_TOP and "__pycache__" not in rel.parts
            and not rel.name.startswith("test_") and rel.suffix != ".pyc" and rel.name != ".DS_Store")


def crlf(data):
    return data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")  # cmd needs CRLF even if git checked out LF


def build_zip(out, build=True):
    if build:
        npm = shutil.which("npm")
        if npm is None:
            raise SystemExit("npm not found: install Node.js to build the UI")
        subprocess.run([npm, "--prefix", "ui", "run", "build"], cwd=str(ROOT), check=True)
    if not (ROOT / "api" / "static" / "index.html").is_file():
        raise SystemExit("UI not built: run npm --prefix ui run build")
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(str(out), "w", zipfile.ZIP_DEFLATED) as z:
        for name in ("Start.bat", "README.txt"):
            z.writestr("%s/%s" % (TOP, name), crlf((ROOT / name).read_bytes()))
        for p in sorted((ROOT / "api").rglob("*")):
            rel = p.relative_to(ROOT / "api")
            if p.is_file() and keep(rel):
                z.write(str(p), "%s/api/%s" % (TOP, rel.as_posix()))
    return out


if __name__ == "__main__":
    print(build_zip(ROOT / "dist" / "JobHelper.zip", "--no-build" not in sys.argv))

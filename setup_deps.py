"""Dependency setup. Called by start.bat on every launch; exits immediately if requirements.txt hasn't changed.

If one package fails, the others are still installed (the panel warns in the tools that need it).
Exit codes: 0 = ok, 1 = some optional packages failed, 2 = the panel cannot run.
"""
import hashlib
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
REQ = BASE / "requirements.txt"
STAMP = Path(sys.prefix) / "setup.ok"
FAILED = BASE / "data" / "failed_packages.txt"
CRITICAL = ("fastapi", "uvicorn", "python-multipart")


def req_lines():
    out = []
    for line in REQ.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            out.append(line)
    return out


def pip(*args):
    return subprocess.call([sys.executable, "-m", "pip", *args, "--disable-pip-version-check"])


def main():
    force = "--force" in sys.argv
    digest = hashlib.sha256(REQ.read_bytes() + sys.version.encode()).hexdigest()
    if not force and STAMP.exists() and STAMP.read_text().strip() == digest:
        return 0
    v = sys.version_info
    print("=" * 64)
    print("  FileKnife - first-time setup / update")
    print(f"  Python {v.major}.{v.minor}.{v.micro}")
    print("  This needs an internet connection and can take a few minutes.")
    print("=" * 64)
    if v < (3, 10):
        print("[ERROR] Python 3.10 or newer is required (3.12 recommended).")
        return 2
    if v >= (3, 14):
        print("[WARNING] Python 3.14 is very new; some packages may not have builds yet. If you run into problems, install Python 3.12.")
    pip("install", "--upgrade", "pip", "wheel", "-q")
    lines = req_lines()
    print("\nInstalling packages...\n")
    failed = []
    if pip("install", "-r", str(REQ)) != 0:
        print("\nBulk install failed; trying packages one by one...\n")
        for line in lines:
            if pip("install", line, "-q") != 0:
                print(f"  [FAILED] {line}")
                failed.append(line)
    crit = [f for f in failed if any(f.lower().startswith(c) for c in CRITICAL)]
    FAILED.parent.mkdir(parents=True, exist_ok=True)
    if crit:
        print("\n[ERROR] Packages the panel needs could not be installed:", ", ".join(crit))
        print("Check your internet connection and run start.bat again.")
        return 2
    STAMP.write_text(digest)
    if failed:
        FAILED.write_text("\n".join(failed), encoding="utf-8")
        print("\n[WARNING] These packages could not be installed; the tools that need them may not work:")
        for f in failed:
            print("   -", f)
        print("You can try installing them again from Settings in the panel.\n")
        return 1
    FAILED.unlink(missing_ok=True)
    print("\nSetup complete.\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())

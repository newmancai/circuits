"""Restore the frozen offline runner into a new directory. Python 3.11+."""
import argparse
import hashlib
from pathlib import Path, PurePosixPath
import zipfile

ROOT = Path(__file__).resolve().parent
EXPECTED = "5ab3e2e7930483c43c1d6a4430604203b82aa078609635b937882c200c6762df"
PREFIX = "H200-Task2/"


def restore(archive, output, verify_only):
    with archive.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != EXPECTED:
            raise ValueError("Need the unmodified H200-SPICE-Task2-Run.zip")
    with zipfile.ZipFile(archive) as z:
        manifest = z.read(PREFIX + "SHA256SUMS").decode().splitlines()
        files = {k: h for h, k in (line.split("  ", 1) for line in manifest)}
        reviewed = 0
        for f in (ROOT / "v10").rglob("*"):
            if not f.is_file():
                continue
            k = f.relative_to(ROOT / "v10").as_posix()
            if k not in files:
                continue
            if hashlib.sha256(f.read_bytes()).hexdigest() != files[k]:
                raise ValueError("Local file differs from the frozen build: " + k)
            reviewed += 1
        if not verify_only:
            output.mkdir(parents=True, exist_ok=False)
        for k in [*files, "SHA256SUMS"]:
            path = PurePosixPath(k)
            if path.is_absolute() or ".." in path.parts or "\\" in k or ":" in k:
                raise ValueError(k)
            b = z.read(PREFIX + k)
            if k in files and hashlib.sha256(b).hexdigest() != files[k]:
                raise ValueError(k)
            if not verify_only:
                dst = output / path
                dst.parent.mkdir(parents=True, exist_ok=True)
                with dst.open("xb") as f:
                    f.write(b)
                if k.endswith(".sh"):
                    dst.chmod(0o755)
        print("Verified", reviewed, "local files and", len(files), "archive entries")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--verify-only", action="store_true")
    args = p.parse_args()
    restore(args.archive, args.output, args.verify_only)

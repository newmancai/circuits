"""Small offline checks for the published tree. No network or CI credentials."""
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
LOCAL_DIRS = {"archives", "work", "build", "publicsrc", "private", "fork47", ".ssh"}
LOCAL_SUFFIXES = set("""
    .zip .tgz .gz .tar .7z .whl .log .out .raw .lib .lic .key .pem .pfx .p12 .kdbx
    .mtx .cir .sp .net .spice .model .ncu-rep .nsys-rep .o .so .dll .exe .cubin .pyc
""".split())
EXAMPLES = {"examples/" + name for name in ("rc.cir", "sweep.sp", "system.mtx", "rhs.mtx")}


def files():
    if (ROOT / ".git").exists():
        names = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT)
        return [ROOT / item for item in names.decode("utf-8").split("\0") if item]
    # Extracted source snapshots have no Git index. Only inspect maintained paths.
    return [p for folder in ("app", "docs", "tests", "tools", "examples", ".github")
            for p in (ROOT / folder).rglob("*") if p.is_file() and "__pycache__" not in p.parts]


def inspect(path):
    rel = path.relative_to(ROOT)
    if path.is_symlink() or not path.is_file():
        yield f"missing or linked file {rel}"
        return
    if (LOCAL_DIRS.intersection(part.lower() for part in rel.parts)
            or path.name.lower().startswith(".env") or path.name.lower() in {"id_rsa", "id_ed25519"}
            or (path.suffix.lower() in LOCAL_SUFFIXES and rel.as_posix() not in EXAMPLES)):
        yield f"local-only path {rel}"
    if path.stat().st_size > 10 * 1024 * 1024:
        yield f"large artifact {rel}"
    if path.suffix == ".py" or rel.as_posix() == "spicex":
        if rel.parts[0] not in ("v10", "task1"):
            compile(path.read_bytes(), str(rel), "exec")


def links():
    docs = [*ROOT.glob("*.md"), *(ROOT / "docs").rglob("*.md"), *(ROOT / "app").glob("*.md"),
            *(ROOT / "v11").glob("*.md"), ROOT / "task1/README.md"]
    for page in docs:
        for url in re.findall(r"\[[^\]\n]*\]\(([^)\s]+)\)", page.read_text(encoding="utf-8")):
            if url.startswith(("https://", "http://", "mailto:")):
                continue
            target, _, fragment = url.partition("#")
            dest = (page.parent / target).resolve() if target else page
            if not dest.is_relative_to(ROOT) or not dest.exists():
                yield f"{page.name} links to missing file {url}"
            elif fragment and dest.suffix == ".md":
                headers = re.findall(r"^#+\s+(.+)$", dest.read_text(encoding="utf-8"), re.M)
                ids = {re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-") for h in headers}
                if fragment not in ids:
                    yield f"{page.name} links to missing section {url}"


def workflows():
    directory = ROOT / ".github/workflows"
    for name in ("ci.yml", "native.yml"):
        text = (directory / name).read_text(encoding="utf-8")
        if "permissions:\n  contents: read" not in text or "pull_request_target" in text:
            yield f"review permissions in {name}"
        for action in re.findall(r"^\s*-?\s*uses:\s*(\S+)", text, re.M):
            if not re.fullmatch(r"[\w./-]+@[a-f0-9]{40}", action):
                yield f"expected a pinned action in {name}: {action}"
        if name == "ci.yml" and "self-hosted" in text:
            yield "use hosted runners in PR checks"


def main():
    paths = files()
    issues = [error for path in paths for error in inspect(path)]
    issues.extend(links())
    issues.extend(workflows())
    if issues:
        sys.exit("\n".join(issues))
    print(f"Checked {len(paths)} files, maintained documentation links and workflow references.")


if __name__ == "__main__":
    main()

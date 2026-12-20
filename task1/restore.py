"""Audit task 1 files and optionally restore a matching offline ZIP. Python 3.11+."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import zipfile

base = Path(__file__).resolve().parent


def check(key, entry):
    for rel, want in entry['local'].items():
        data = (base/key/rel).read_bytes()
        if hashlib.sha256(data).hexdigest() != want:
            raise ValueError(f'Local version mismatch {key}/{rel}')
    print(key, len(entry['local']), 'verified')


def materialize(archive, output, key, entry):
    with archive.open('rb') as f:
        if hashlib.file_digest(f, 'sha256').hexdigest() != entry['sha256']:
            raise ValueError('Need original H200-' + key + '.zip')
    output.mkdir(parents=True, exist_ok=False)
    with zipfile.ZipFile(archive) as z:
        found = set()
        for member in z.infolist():
            prefix, _, name = member.filename.partition('/')
            path = PurePosixPath(name)
            if (prefix != entry['prefix'] or path.is_absolute() or '..' in path.parts
                    or '\\' in name or ':' in name):
                raise ValueError(member.filename)
            if member.is_dir():
                continue
            if name in entry['local']:
                data = (base/key/name).read_bytes()
                if data != z.read(member):
                    raise ValueError(name)
                found.add(name)
            else:
                data = z.read(member)
            dest = output / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open('xb') as f:
                f.write(data)
            if name.endswith('.sh'):
                dest.chmod(0o755)
        if found != set(entry['local']):
            raise ValueError('Incomplete package')
    print('Restored', output)


if __name__ == '__main__':
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('archive', type=Path, nargs='?')
    args.add_argument('output', type=Path, nargs='?')
    a = args.parse_args()
    packages = json.loads((base/'frozen.json').read_text())
    if not a.archive and not a.output:
        for name, pkg in packages.items():
            check(name, pkg)
    else:
        tag = a.archive.stem.removeprefix('H200-')
        if not a.output or tag not in packages:
            args.error('Expected H200-<package>.zip and a new output folder')
        check(tag, packages[tag])
        materialize(a.archive, a.output, tag, packages[tag])

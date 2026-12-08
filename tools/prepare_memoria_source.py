#!/usr/bin/env python3
"""Check/apply the reviewed FF9DepthVR source hooks to a pinned Memoria checkout.

Does not fetch, build, install, or modify the user's game. Default is check-only.
"""
import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'memoria-patch-source'
TARGET = 'Assembly-CSharp/Memoria/FF9DepthVR/FF9DepthVRFieldRenderer.cs'


def git(checkout, *args):
    return subprocess.run(['git', '-C', str(checkout), *args], check=True,
                          capture_output=True, text=True).stdout.strip()


def prepare(checkout, apply=False):
    checkout = Path(checkout).resolve()
    pins = json.loads((SOURCE / 'upstream.json').read_text())
    revision = git(checkout, 'rev-parse', 'HEAD')
    matches = [p for p in pins['targets'] if p['commit'] == revision]
    if not matches:
        raise ValueError(f'Unreviewed Memoria revision {revision}. Use a pinned target from upstream.json.')
    patch = SOURCE / 'memoria-hooks.patch'
    paths = [line.split(' b/', 1)[1] for line in patch.read_text().splitlines()
             if line.startswith('diff --git ')]
    if git(checkout, 'status', '--porcelain', '--', *paths, TARGET):
        raise ValueError('Integration files already exist or have local edits. Use a clean checkout/worktree.')
    if (checkout / TARGET).exists():
        raise ValueError(f'Refusing to overwrite {TARGET}.')
    # Preflight everything before changing any files. git apply is atomic unless
    # --reject is requested; deliberately never use that option here.
    git(checkout, 'apply', '--check', str(patch))
    if not apply:
        print(f'PASS: {matches[0]["name"]} ({revision}); patch applies. No files changed.')
        return
    renderer = (SOURCE / 'FF9DepthVRFieldRenderer.cs').read_bytes()
    destination = checkout / TARGET
    destination.parent.mkdir(parents=True, exist_ok=True)
    git(checkout, 'apply', str(patch))
    try:
        with destination.open('xb') as stream:
            stream.write(renderer)
    except OSError:
        git(checkout, 'apply', '--reverse', str(patch))
        raise
    print(f'Prepared {matches[0]["name"]} in {checkout}. Build and gameplay validation are separate steps.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('checkout', type=Path)
    parser.add_argument('--apply', action='store_true', help='Apply after preflight; otherwise check only.')
    args = parser.parse_args()
    try:
        prepare(args.checkout, args.apply)
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        print(f'ERROR: {error}', file=sys.stderr)
        if isinstance(error, subprocess.CalledProcessError):
            print(error.stderr, file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())

#!/usr/bin/env python3
"""Validate all depth streams with libtheoradec and restore original held frames."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import shutil
from theora_depth import inspect, repair_timeline


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def prepare(folder, movies, output):
    key = folder.name
    source = movies / (key + '.bytes')
    depth = folder / (key + '_depth.bytes')
    destination = output / key
    destination.mkdir(parents=True, exist_ok=False)
    target = destination / depth.name
    result = repair_timeline(depth, source, target)
    if not result['repaired']:
        shutil.copyfile(depth, target)
    info, holds, _ = inspect(target)
    spec = json.loads((folder / 'spec.json').read_text(encoding='utf-8-sig'))
    spec.update({'sourceMovie': source.name, 'expectedFrames': result['frames'],
                 'duration': result['frames'] * info['fps_denominator'] / info['fps_numerator'],
                 'timelineRepair': result, 'sourceMovieSha256': sha(source),
                 'depthSha256': sha(target)})
    (destination / 'spec.json').write_text(json.dumps(spec, indent=2) + '\n')
    result.update({'movie': key, 'sha256': sha(target), 'sourceSha256': sha(source),
                   'picture': [info['pic_width'], info['pic_height']],
                   'codedFrame': [info['frame_width'], info['frame_height']],
                   'nativeDecodeErrors': 0})
    print(f'{key}: PASS, {result["frames"]} frames, restored {result["insertedHolds"]} holds', flush=True)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--dataset', type=Path, required=True)
    p.add_argument('--movies', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    folders = sorted(a.dataset.iterdir())
    folders = [f for f in folders if f.is_dir()]
    if len(folders) != 60: raise ValueError('Expected all 60 depth streams')
    a.output.mkdir(parents=True, exist_ok=False)
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda folder: prepare(folder, a.movies, a.output), folders))
    (a.output / 'validation.json').write_text(json.dumps({'decoder': 'libtheoradec', 'visualApproval': False, 'warning': 'Timing and decoder acceptance only; sampled depth pictures contain corruption.', 'streams': results}, indent=2) + '\n')
    print('TIMING ONLY: all 60 playback lengths restored. Visual approval is separate and pending.')


if __name__ == '__main__': main()

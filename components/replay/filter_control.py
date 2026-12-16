"""Reviewer-only historical control. Run from the LLMem Git root."""
import os
from pathlib import Path
import subprocess
import tempfile

BASE = '711b0dc5ca24c28d0d1fca231c9ad411210e87da'
FIX = 'b825841c4f777da369f47210fa852e059e02e744'
TEST = 'TestTUIFilterBarVisibleAtMinimumSize'
MODULE = 'components/continuity'
FILE = 'cmd/llewm/tui_test.go'


def git(*args):
    return subprocess.check_output(['git', '--no-replace-objects', *args])


def check(ref):
    cache = Path(subprocess.check_output(['go', 'env', 'GOCACHE'], text=True).strip())
    with tempfile.TemporaryDirectory(dir=cache) as scratch:
        subprocess.run(['tar', '-xf', '-', '-C', scratch], check=True,
                       input=git('archive', ref, MODULE))
        root = Path(scratch) / MODULE
        (root / FILE).write_bytes(git('show', f'{FIX}:{MODULE}/{FILE}'))
        env = dict(os.environ, GOWORK='off', GOPROXY='off', GOTOOLCHAIN='local',
                   GOTMPDIR=scratch, GOFLAGS='')
        result = subprocess.run(
            ['go', 'test', '-mod=readonly', '-count=1', '-timeout=2m',
             '-run', f'^{TEST}$', '-v', './cmd/llewm'],
            env=env, cwd=root, text=True, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, timeout=180)
        if ref == BASE:
            ok = (result.returncode == 1 and f'--- FAIL: {TEST} ' in result.stdout
                  and 'filter bar = "", want "FILTER: all  [f: change]"' in result.stdout)
        else:
            ok = result.returncode == 0 and f'--- PASS: {TEST} ' in result.stdout
        if not ok:
            raise RuntimeError(f'unexpected control result at {ref}: {result.stdout[-1000:]}')
        print(ref, 'expected failure' if ref == BASE else 'pass')


if __name__ == '__main__':
    for revision in (BASE, FIX):
        check(revision)

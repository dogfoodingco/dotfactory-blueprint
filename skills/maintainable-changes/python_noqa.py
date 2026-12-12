#!/usr/bin/env python3
"""Inventory Python noqa directives in a Git commit. With --base, reject growth."""
import argparse
from collections import Counter
import io
import os
import re
import subprocess
import sys
import tokenize


DIRECTIVE = re.compile(r'#\s*(?:(ruff|flake8)\s*:\s*)?noqa\b', re.I)
CODES = re.compile(r'\s*:\s*([A-Z]+\d+(?:[,\s]+[A-Z]+\d+)*)\b', re.I)


def suppressions(source):
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type != tokenize.COMMENT:
            continue
        for match in DIRECTIVE.finditer(token.string):
            scope = match.group(1).lower() if match.group(1) else 'line'
            codes = CODES.match(token.string, match.end())
            rules = re.split(r'[,\s]+', codes[1].upper()) if codes else ['*']
            for rule in rules:
                yield scope, rule


def git(root, *args, allow_empty=False):
    result = subprocess.run(
        ['git', '-C', root, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        env={k: v for k, v in os.environ.items() if not k.startswith('GIT_')}, timeout=60,
    )
    if result.returncode and not (allow_empty and result.returncode == 1):
        raise ValueError('Git ' + args[0] + ' failed. Check the repository and fetch both commits.')
    return result.stdout


def inventory(root, revision):
    sha = git(root, 'rev-parse', '--verify', '--end-of-options', revision + '^{commit}').strip().decode()
    paths = ('--', '*.py', '*.pyi')
    names = git(root, 'ls-tree', '-rz', '--name-only', sha).split(b'\0')
    files = sum(name.endswith((b'.py', b'.pyi')) for name in names)
    counts = Counter()
    # Only tokenize candidate blobs. Git reads the commit, never a checkout or local ignore file.
    candidates = git(root, 'grep', '-ailz', '-e', 'noqa', sha, *paths, allow_empty=True)
    for name in candidates.split(b'\0'):
        if not name:
            continue
        path = os.fsdecode(name.split(b':', 1)[1])
        raw = git(root, 'cat-file', 'blob', os.fsdecode(name))
        try:
            counts.update((path, scope, rule) for scope, rule in suppressions(raw.decode('utf-8-sig')))
        except (UnicodeError, SyntaxError, tokenize.TokenError) as error:
            raise ValueError(f'cannot tokenize {ascii(path)} as UTF-8 Python') from error
    return files, counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', default='.')
    parser.add_argument('--revision', default='HEAD')
    parser.add_argument('--base', help='compare against this exact commit instead of listing debt')
    args = parser.parse_args()
    try:
        files, counts = inventory(args.root, args.revision)
        base = inventory(args.root, args.base)[1] if args.base is not None else None
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        print('FAIL Python noqa inventory:', error, file=sys.stderr)
        return 2
    print(f'Python inventory: {files} paths, {sum(counts.values())} noqa rule suppressions')
    findings = counts if base is None else counts - base
    for (path, scope, rule), count in sorted(findings.items()):
        print(f'{ascii(path)}: {scope} noqa {rule} x{count}')
    if base is not None and findings:
        print('FAIL new suppressions. Fix the flagged code. For E402, move path setup into the launcher.')
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

"""List the committed diff and size the extra area reviews for SKILL.md."""

import json
import re
import subprocess
import sys


# OMP: packages/coding-agent/src/extensibility/custom-commands/bundled/review/diff.ts
EXCLUDED = re.compile(
    r"\.lock$|-lock\.(json|ya?ml)$|\.min\.(js|css)$|\.generated\.|\.(snap|map)$"
    r"|^(dist|build|out)/|node_modules/|vendor/"
    r"|\.(?i:png|jpe?g|gif|ico|webp|avif|woff2?|ttf|eot|otf|pdf|zip|tar|gz|rar|7z)$"
)


def group_count(lines, files):
    if lines < 100 or files <= 2:
        return 1
    if lines < 500:
        return 2
    if lines < 2000:
        return min(4, (files + 2) // 3)
    if lines < 5000:
        return min(8, (files + 1) // 2)
    return min(16, files)


def changes(base, head):
    raw = subprocess.check_output([
        'git', 'diff', '--numstat', '-z', '--find-renames', base, head, '--'
    ])
    fields = iter(raw.decode('utf-8', 'surrogateescape').split('\0'))
    for entry in fields:
        if not entry:
            break
        added, removed, path = entry.split('\t', 2)
        # With -z a rename has an empty path followed by two separate fields.
        paths = [path] if path else [next(fields), next(fields)]
        lines = 0 if added == '-' else int(added) + int(removed)
        yield lines, paths


def main(base, head):
    rows = []
    total = eligible = files = 0
    for lines, paths in changes(base, head):
        total += lines
        if EXCLUDED.search(paths[-1]):
            number = 'excluded'
        else:
            files += 1
            eligible += lines
            number = files
        names = ' -> '.join(json.dumps(path, ensure_ascii=False) for path in paths)
        rows.append(f'{number}\t{lines}\t{names}')
    if not rows:
        sys.exit('Empty diff')
    print(f'Full diff: {total} changed lines in {len(rows)} files')
    print(f'Eligible: {eligible} changed lines in {files} files')
    print(f'Groups: {group_count(eligible, files)}')
    print('ID\tLines\tPath', *rows, sep='\n')


if __name__ == '__main__':
    main(*sys.argv[1:])

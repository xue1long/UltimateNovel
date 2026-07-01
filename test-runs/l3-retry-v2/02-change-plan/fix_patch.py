"""Fix payload.patch by prepending diff --git headers and computing @@ hunk ranges."""
import sys

src_path = r"C:\Users\hp\OneDrive\240 - 项目\skill-evolution-studio\test-runs\l3-retry-v2\02-change-plan\payload.patch"
out_path = r"C:\Users\hp\OneDrive\240 - 项目\skill-evolution-studio\test-runs\l3-retry-v2\02-change-plan\payload.fixed.patch"

src = open(src_path, 'r', encoding='utf-8').read()
lines = src.split('\n')


def count_lines_in_hunk(start_idx):
    """Count + and - lines in the hunk body starting AFTER `--- ` and `+++ `."""
    j = start_idx + 2
    plus = minus = 0
    while j < len(lines) and not lines[j].startswith('--- '):
        ln = lines[j]
        if ln.startswith('+'):
            plus += 1
        elif ln.startswith('-'):
            minus += 1
        j += 1
    return plus, minus


result = []
i = 0
N = len(lines)
while i < N:
    ln = lines[i]
    if ln.startswith('--- '):
        src_pat = ln[4:]
        j = i + 1
        if j < N and lines[j].startswith('+++ '):
            dst_pat = lines[j][4:]
            result.append('diff --git a' + dst_pat + ' b' + dst_pat)
            if src_pat == '/dev/null':
                plus, _ = count_lines_in_hunk(i)
                result.append('new file mode 100644')
                result.append('--- ' + src_pat)
                result.append('+++ ' + dst_pat)
                result.append('@@ -0,0 +1,' + str(plus) + ' @@')
                k = j + 1
                while k < N and not lines[k].startswith('--- '):
                    result.append(lines[k])
                    k += 1
                i = k
                continue
            else:
                # Existing file modify. Preserve original @@ header if any.
                result.append('--- ' + src_pat)
                result.append('+++ ' + dst_pat)
                k = j + 1
                while k < N and not lines[k].startswith('--- '):
                    result.append(lines[k])
                    k += 1
                i = k
                continue
        else:
            result.append(ln)
            i += 1
    else:
        result.append(ln)
        i += 1

open(out_path, 'w', encoding='utf-8').write('\n'.join(result))
print('DONE. Output lines:', len(result))
print('Output file:', out_path)
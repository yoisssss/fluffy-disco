wf = '.github/workflows/deploy-web.yml'
t = open(wf, encoding='utf-8').read()
if 'Add loading spinner' in t:
    print('already patched')
    raise SystemExit(0)

L = t.splitlines(True)
out, i = [], 0
while i < len(L):
    s = L[i]
    out.append(s)
    if 'flet build web' in s:
        ind = len(s) - len(s.lstrip())
        j = i + 1
        while j < len(L):
            x = L[j]
            if x.strip() == '':
                out.append(x)
                j += 1
                continue
            if len(x) - len(x.lstrip()) > ind:
                out.append(x)
                j += 1
            else:
                break
        out.append('      - name: Add loading spinner\n')
        out.append('        run: python3 add_spinner.py\n')
        out.append('\n')
        i = j
    else:
        i += 1

open(wf, 'w', encoding='utf-8').write(''.join(out))
print('patched')

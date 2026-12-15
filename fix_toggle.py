src = 'src/main.py'
t = open(src, encoding='utf-8').read()

anchor = "sidebar_container.width = 260 if sidebar_container.width == 0 else 0"
if anchor + "\n                page.update()" in t:
    print('already patched')
    raise SystemExit(0)
if anchor not in t:
    print('anchor not found')
    raise SystemExit(1)

t = t.replace(anchor, anchor + "\n                page.update()", 1)
open(src, 'w', encoding='utf-8').write(t)
print('patched: toggle_sidebar теперь перерисовывает экран')

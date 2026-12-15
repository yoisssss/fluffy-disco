src = 'src/main.py'
t = open(src, encoding='utf-8').read()

if '_on_page_resize' in t:
    print('patch already applied')
    raise SystemExit(0)

anchor = "            page.add(ft.SafeArea(ft.Row([sidebar_container, chat_area], expand=True), expand=True))"
if anchor not in t:
    print('anchor not found — пришлите вывод sed -n "815,825p" src/main.py')
    raise SystemExit(1)

insert = (
    "            if page.width < 700:\n"
    "                sidebar_container.width = 0\n"
    "            def _on_page_resize(e=None):\n"
    "                if page.width < 700 and sidebar_container.width:\n"
    "                    sidebar_container.width = 0\n"
    "                    page.update()\n"
    "            page.on_resize = _on_page_resize\n"
    "\n"
)
t = t.replace(anchor, insert + anchor, 1)
open(src, 'w', encoding='utf-8').write(t)
print('patched:', src)

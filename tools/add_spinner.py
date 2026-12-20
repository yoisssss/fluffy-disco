# Вставляет спиннер загрузки в build/web/index.html
path = 'build/web/index.html'
text = open(path, encoding='utf-8').read()

if 'boot-loader' in text:
    print('spinner already present')
    raise SystemExit(0)

parts = [
    '<style>',
    '#boot-loader{position:fixed;inset:0;display:flex;',
    'align-items:center;justify-content:center;',
    'background:#000;z-index:9999}',
    '#boot-loader .spin{width:48px;height:48px;',
    'border:4px solid rgba(255,255,255,.15);',
    'border-top-color:#fff;border-radius:50%;',
    'animation:boot-spin 1s linear infinite}',
    '@keyframes boot-spin',
    '{to{transform:rotate(360deg)}}',
    '</style>',
    '<div id="boot-loader">',
    '<div class="spin"></div></div>',
    '<script>',
    "window.addEventListener('flutter-first-frame',",
    'function() {',
    "var el = document.getElementById('boot-loader');",
    'if (el) el.remove();',
    '});',
    '</script>',
]
html = chr(10).join(parts) + chr(10)

if '</body>' not in text:
    print('no closing body tag')
    raise SystemExit(1)

text = text.replace('</body>', html + '</body>', 1)
open(path, 'w', encoding='utf-8').write(text)
print('spinner added')

src = 'src/main.py'
t = open(src, encoding='utf-8').read()

if '_store_get' in t:
    print('patch already applied')
    raise SystemExit(0)

old_init = """    session_store = None
    try:
        session_store = ft.SharedPreferences()
    except Exception: pass
    if session_store is not None:
        try:
            already = session_store.page is not None
        except Exception:
            already = False
        if not already:
            try: page.register_service(session_store)
            except Exception: pass
"""

new_init = """    session_store = None
    for _mk in (lambda: ft.SharedPreferences(), lambda: ft.SharedPreferences(page=page)):
        try:
            session_store = _mk()
            break
        except Exception:
            session_store = None
    if session_store is not None:
        try:
            _already = getattr(session_store, "page", None) is not None
        except Exception:
            _already = False
        if not _already:
            for _reg in (lambda: page.services.append(session_store), lambda: page.register_service(session_store)):
                try:
                    _reg()
                    break
                except Exception:
                    continue

    async def _store_set(key, value):
        try:
            if session_store is not None and getattr(session_store, "page", None) is not None:
                await session_store.set(key, value)
                return
        except Exception:
            pass
        try:
            await page.client_storage.set(key, value)
        except Exception:
            pass

    async def _store_get(key):
        try:
            if session_store is not None and getattr(session_store, "page", None) is not None:
                _d = await session_store.get(key)
                if _d is not None:
                    return _d
        except Exception:
            pass
        try:
            return await page.client_storage.get(key)
        except Exception:
            return None

    async def _store_remove(key):
        try:
            if session_store is not None and getattr(session_store, "page", None) is not None:
                await session_store.remove(key)
        except Exception:
            pass
        try:
            await page.client_storage.remove(key)
        except Exception:
            pass
"""

old_save = '''    async def save_session(token, email, uid, name):
        try:
            if session_store is not None:
                await session_store.set("flet_messenger_session", json.dumps({"token": token, "email": email, "uid": uid, "name": name}))
        except Exception: pass
'''
new_save = '''    async def save_session(token, email, uid, name):
        await _store_set("flet_messenger_session", json.dumps({"token": token, "email": email, "uid": uid, "name": name}))
'''

old_load = '''    async def load_session():
        try:
            if session_store is not None:
                data = await session_store.get("flet_messenger_session")
                if data: return json.loads(data)
        except Exception: pass
        return None
'''
new_load = '''    async def load_session():
        data = await _store_get("flet_messenger_session")
        if data:
            try:
                return json.loads(data)
            except Exception:
                return None
        return None
'''

old_clear = '''    async def clear_session():
        try:
            if session_store is not None:
                await session_store.remove("flet_messenger_session")
        except Exception: pass
'''
new_clear = '''    async def clear_session():
        await _store_remove("flet_messenger_session")
'''

for old, new, name in ((old_init, new_init, 'init'), (old_save, new_save, 'save'), (old_load, new_load, 'load'), (old_clear, new_clear, 'clear')):
    if old not in t:
        print('NOT FOUND block:', name)
        raise SystemExit(1)
    t = t.replace(old, new, 1)

open(src, 'w', encoding='utf-8').write(t)
print('patched:', src)

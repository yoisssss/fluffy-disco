# -*- coding: utf-8 -*-
import warnings
warnings.filterwarnings("ignore", category=FutureWarning)

import flet as ft
import datetime
import asyncio
import json
import logging
import sys
import time
from pyodide.http import pyfetch

from aiva_core import (
    FILE_TEXT_FALLBACK,
    IMAGE_TEXT_FALLBACK,
    PRESENCE_HEARTBEAT_SECONDS,
    REACTION_EMOJIS,
    STICKERS,
    STICKER_TEXT_FALLBACK,
    VIDEO_EXTENSION_MIMES,
    VIDEO_TEXT_FALLBACK,
    admin_session_payload,
    dm_chat_key,
    file_download_data,
    format_file_size,
    format_message_time,
    image_download_data,
    is_presence_online,
    is_temp_email,
    is_valid_email,
    is_verify_request_approved,
    make_file_payload,
    make_image_data_url,
    make_reply_payload,
    make_video_payload,
    message_deleted_for_path,
    message_reaction_path,
    message_text_for_send,
    messages_path,
    new_incoming_messages,
    normalize_email,
    normalize_file_payload,
    normalize_image_data_url,
    normalize_reactions,
    normalize_reply,
    normalize_sticker_id,
    normalize_video_payload,
    notification_text,
    parse_messages,
    parse_verified_uids,
    presence_payload,
    responsive_dialog_size,
    utc_now_iso,
    utc_now_ms,
    video_download_data,
    visible_messages_for,
    with_auth_param,
)

log = logging.getLogger("aiva")

try:
    import flet_notifications as ftn
except Exception:
    ftn = None

storage = None
_idb_ok = False
if sys.platform == "emscripten":
    import js
    try: storage = js.localStorage
    except Exception:
        try: storage = js.window.localStorage
        except Exception as ex:
            log.debug("localStorage недоступен: %s", ex)
    # на сайте Python работает в worker, где localStorage недоступен — используем IndexedDB
    try:
        from pyodide.code import eval_js as _eval_js
    except Exception:
        _eval_js = None
    if _eval_js:
        try:
            _eval_js(r"""
            (() => {
                const openDb = () => new Promise((res, rej) => {
                    const req = indexedDB.open("aivaSession", 1);
                    req.onupgradeneeded = () => { try { req.result.createObjectStore("kv"); } catch (e) {} };
                    req.onsuccess = () => res(req.result);
                    req.onerror = () => rej(req.error);
                });
                globalThis.aivaIdbGet = async (k) => {
                    const db = await openDb();
                    return await new Promise((res) => {
                        const tx = db.transaction("kv", "readonly");
                        const g = tx.objectStore("kv").get(k);
                        g.onsuccess = () => res(g.result === undefined ? null : g.result);
                        g.onerror = () => res(null);
                    });
                };
                globalThis.aivaIdbSet = async (k, v) => {
                    const db = await openDb();
                    return await new Promise((res) => {
                        const tx = db.transaction("kv", "readwrite");
                        tx.objectStore("kv").put(v, k);
                        tx.oncomplete = () => res(true);
                        tx.onerror = () => res(false);
                    });
                };
                globalThis.aivaIdbDel = async (k) => {
                    const db = await openDb();
                    return await new Promise((res) => {
                        const tx = db.transaction("kv", "readwrite");
                        tx.objectStore("kv").delete(k);
                        tx.oncomplete = () => res(true);
                        tx.onerror = () => res(false);
                    });
                };
                return true;
            })()
            """)
            _idb_ok = hasattr(js, "aivaIdbGet")
        except Exception:
            _idb_ok = False

API_KEY = "AIzaSyB4Ari33PZQhU0DUFU_yiqzFc5VwGnmbTI"
DB_URL = "https://messenger-8b3b0-default-rtdb.europe-west1.firebasedatabase.app"
CURRENT_VERSION = 1
# галочка верификации (PNG base64, прозрачный фон); настройка в БД: settings/verified = "uid1,uid2"
VERIFIED_BADGE_B64 = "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"

def main(page: ft.Page):
    page.title = "Aiva"
    page.padding = 0
    page.dark_theme = ft.Theme(color_scheme=ft.ColorScheme(primary="#FFA500", secondary="#FF8C00", surface="#0B132B", on_surface="white"))
    page.theme = ft.Theme(color_scheme=ft.ColorScheme(primary="#5A67D8", secondary="#9F7AEA", surface="#F0F2F5", on_surface="black"))
    page.theme_mode = ft.ThemeMode.DARK

    user_info, current_email, current_uid, current_name, active_chat_id = None, "", "", "", None
    is_maintenance = False
    maintenance_watch_running = False
    poll_generation = 0
    verified_uids = set()
    admin_uid = ""
    # Админ-сессия живёт только в памяти: ключ и сессия не сохраняются в браузере.
    admin_session_until = 0.0
    admin_session_uid = ""

    notify_state = {
        "service": None,
        "granted": False,
        "auto_requested": False,
        "session": 0,
        "watch_token": 0,
        "known": {},
        "peers": set(),
        "next_id": 1,
        "switch_chat": None,
        "refresh_sidebar": None,
        "options": None,
    }

    def _register_page_service(service):
        try:
            registry = getattr(page, "_services", None)
            if registry is not None:
                existing = getattr(registry, "_services", [])
                if not any(item is service for item in existing):
                    registry.register_service(service)
                return
        except Exception as ex:
            log.debug("register_service: %s", ex)
        try:
            page.services.append(service)
        except Exception as ex:
            log.debug("services.append: %s", ex)

    async def _on_notification_tap(e):
        raw = getattr(e, "payload", None)
        try:
            data = json.loads(raw or "")
        except Exception:
            return
        chat_id = str(data.get("chat_id") or "")
        title = str(data.get("title") or chat_id)
        switch = notify_state.get("switch_chat")
        if not chat_id or switch is None or active_chat_id is None or is_maintenance:
            return
        try:
            await switch(chat_id, title)
        except Exception as ex:
            log.debug("notification tap: %s", ex)

    if ftn is not None:
        try:
            _notify_svc = ftn.Notifications(on_tap=lambda e: page.run_task(_on_notification_tap, e))
            notify_state["service"] = _notify_svc
            _register_page_service(_notify_svc)
        except Exception as ex:
            log.warning("flet-notifications недоступен: %s", ex)

    image_picker = ft.FilePicker()
    _register_page_service(image_picker)
    file_picker = ft.FilePicker()
    _register_page_service(file_picker)

    def is_admin_account():
        return bool(admin_uid and current_uid and current_uid == admin_uid)

    SESSION_KEY = "flet_messenger_session"

    # Надёжное хранение сессии: основной способ — Flet SharedPreferences (работает в web worker),
    # плюс резервные localStorage/IndexedDB на случай недоступности сервиса.
    session_store = None
    for _mk in (lambda: ft.SharedPreferences(), lambda: ft.SharedPreferences(page=page)):
        try:
            session_store = _mk()
            break
        except Exception:
            session_store = None
    if session_store is not None:
        try:
            if getattr(session_store, "page", None) is None:
                page.services.append(session_store)
        except Exception as ex:
            log.debug("session_store: регистрация: %s", ex)

    def _parse_session(raw):
        if not raw:
            return None
        if not isinstance(raw, str):
            try:
                raw = str(raw)
            except Exception:
                return None
        try:
            obj = json.loads(raw)
        except Exception:
            return None
        if isinstance(obj, dict) and obj.get("token") and obj.get("email") and obj.get("uid"):
            return obj
        return None

    async def save_session(token, email, uid, name):
        payload = json.dumps({"token": token, "email": email, "uid": uid, "name": name})
        if session_store is not None:
            try:
                await session_store.set(SESSION_KEY, payload)
            except Exception as ex:
                log.warning("save_session: SharedPreferences: %s", ex)
        if storage:
            try:
                storage.setItem(SESSION_KEY, payload)
            except Exception as ex:
                log.debug("save_session: localStorage: %s", ex)
        if _idb_ok:
            try:
                await js.aivaIdbSet(SESSION_KEY, payload)
            except Exception as ex:
                log.warning("save_session: ошибка записи IndexedDB: %s", ex)

    async def load_session():
        if session_store is not None:
            try:
                data = await session_store.get(SESSION_KEY)
                parsed = _parse_session(data)
                if parsed:
                    return parsed
            except Exception as ex:
                log.warning("load_session: SharedPreferences: %s", ex)
        if storage:
            try:
                parsed = _parse_session(storage.getItem(SESSION_KEY))
                if parsed:
                    return parsed
            except Exception as ex:
                log.debug("load_session: localStorage: %s", ex)
        if _idb_ok:
            try:
                data = await js.aivaIdbGet(SESSION_KEY)
                parsed = _parse_session(data)
                if parsed:
                    return parsed
            except Exception as ex:
                log.warning("load_session: ошибка чтения IndexedDB: %s", ex)
        return None

    async def clear_session():
        if session_store is not None:
            try:
                await session_store.remove(SESSION_KEY)
            except Exception as ex:
                log.debug("clear_session: SharedPreferences: %s", ex)
        if storage:
            try:
                storage.removeItem(SESSION_KEY)
            except Exception as ex:
                log.debug("clear_session: localStorage: %s", ex)
        if _idb_ok:
            try:
                await js.aivaIdbDel(SESSION_KEY)
            except Exception as ex:
                log.warning("clear_session: ошибка удаления IndexedDB: %s", ex)

    def reset_auth_state():
        nonlocal user_info, current_email, current_uid, current_name, admin_uid, admin_session_until, admin_session_uid
        user_info = None
        current_email = ""
        current_uid = ""
        current_name = ""
        admin_uid = ""
        admin_session_until = 0.0
        admin_session_uid = ""
        verified_uids.clear()
        notify_state["session"] += 1
        notify_state["watch_token"] += 1
        notify_state["known"] = {}
        notify_state["peers"] = set()
        notify_state["switch_chat"] = None
        notify_state["refresh_sidebar"] = None
        notify_state["auto_requested"] = False

    async def set_presence(uid, online):
        if not uid:
            return
        try:
            res = await put_req(f"{DB_URL}/presence/{uid}.json", presence_payload(online))
            if res.status not in (200, 204):
                log.debug("presence %s (%s): HTTP %s", uid, online, res.status)
        except Exception as ex:
            log.debug("presence %s (%s): %s", uid, online, ex)

    async def _refresh_tokens_async():
        refresh_token = (user_info or {}).get("refreshToken")
        if not refresh_token:
            return False
        try:
            r = await pyfetch(
                f"https://securetoken.googleapis.com/v1/token?key={API_KEY}",
                method="POST",
                headers={"Content-Type": "application/json"},
                body=json.dumps({"grant_type": "refresh_token", "refresh_token": refresh_token}),
            )
            if r.status != 200 or not user_info:
                return False
            data = await r.json()
            user_info["idToken"] = data["id_token"]
            if data.get("refresh_token"):
                user_info["refreshToken"] = data["refresh_token"]
                try:
                    session = await load_session()
                    if session:
                        await save_session(
                            data["refresh_token"],
                            session.get("email", current_email),
                            session.get("uid", current_uid),
                            session.get("name", current_name),
                        )
                except Exception as ex:
                    log.debug("refresh token: сессия не сохранена: %s", ex)
            return True
        except Exception as ex:
            log.debug("refresh token: %s", ex)
            return False

    async def _send_request(method, url, data=None):
        kwargs = {"method": method}
        if method in ("POST", "PUT", "PATCH"):
            kwargs["headers"] = {"Content-Type": "application/json"}
            kwargs["body"] = json.dumps(data)
        return await pyfetch(url, **kwargs)

    async def _request(method, url, data=None):
        if is_maintenance and not is_admin_account():
            raise Exception("Технические работы")
        # Токен добавляем только к запросам Realtime Database, не к Google Identity Toolkit.
        if not url.startswith(DB_URL):
            return await _send_request(method, url, data)
        res = await _send_request(method, with_auth_param(url, (user_info or {}).get("idToken")), data)
        if res.status == 401 and await _refresh_tokens_async():
            res = await _send_request(method, with_auth_param(url, (user_info or {}).get("idToken")), data)
        return res

    async def post_req(url, data):
        return await _request("POST", url, data)

    async def get_req(url):
        return await _request("GET", url)

    async def put_req(url, data):
        return await _request("PUT", url, data)

    async def patch_req(url, data):
        return await _request("PATCH", url, data)

    async def delete_req(url):
        return await _request("DELETE", url)

    async def check_email_real(email):
        # проверка перед регистрацией: корректный ли адрес и принимает ли домен письма
        email = normalize_email(email)
        if not is_valid_email(email):
            raise Exception("Введите корректный email (например, name@example.com)")
        domain = email.split("@")[1]
        if is_temp_email(email):
            raise Exception("Временная почта не подходит — используйте постоянный email")
        checked = False
        for host in ("dns.google", "dns.alidns.com"):
            try:
                r = await (await get_req(f"https://{host}/resolve?name={domain}&type=MX")).json()
                if any(a.get("type") == 15 for a in (r.get("Answer") or [])): return
                r = await (await get_req(f"https://{host}/resolve?name={domain}&type=A")).json()
                if any(a.get("type") == 1 for a in (r.get("Answer") or [])): return
                checked = True
            except Exception:
                continue
        if checked:
            raise Exception("Такая почта не существует: домен не принимает письма. Проверьте адрес.")

    async def send_verify_email():
        # письмо с подтверждением почты через Firebase
        try:
            res = await post_req(f"https://identitytoolkit.googleapis.com/v1/accounts:sendOobCode?key={API_KEY}", {"requestType": "VERIFY_EMAIL", "idToken": user_info["idToken"]})
        except Exception:
            return False, "Не удалось отправить письмо — проверьте интернет и попробуйте снова."
        if res.status != 200:
            _em = ""
            try:
                _j = await res.json()
                _em = str((_j.get("error") or {}).get("message", "") or "")
            except Exception:
                _em = ""
            if "EMAIL_NOT_FOUND" in _em:
                return False, "Аккаунт с такой почтой не найден. Зарегистрируйтесь заново."
            if "TOO_MANY_ATTEMPTS" in _em:
                return False, "Слишком много попыток отправки. Подождите пару минут и попробуйте снова."
            return False, "Не удалось отправить письмо с подтверждением. Нажмите «Отправить письмо заново»."
        return True, ""

    async def get_email_verified():
        # проверяет, подтвердил ли пользователь почту (accounts:lookup)
        try:
            res = await post_req(f"https://identitytoolkit.googleapis.com/v1/accounts:lookup?key={API_KEY}", {"idToken": user_info["idToken"]})
            if res.status == 200:
                users = (await res.json()).get("users") or []
                return bool(users and users[0].get("emailVerified"))
            if res.status == 400 and user_info.get("refreshToken"):
                r = await post_req(f"https://securetoken.googleapis.com/v1/token?key={API_KEY}", {"grant_type": "refresh_token", "refresh_token": user_info["refreshToken"]})
                if r.status == 200:
                    _nd = await r.json()
                    user_info["idToken"] = _nd["id_token"]
                    if _nd.get("refresh_token"): user_info["refreshToken"] = _nd["refresh_token"]
                    res2 = await post_req(f"https://identitytoolkit.googleapis.com/v1/accounts:lookup?key={API_KEY}", {"idToken": user_info["idToken"]})
                    if res2.status == 200:
                        users2 = (await res2.json()).get("users") or []
                        return bool(users2 and users2[0].get("emailVerified"))
            return False
        except Exception:
            raise Exception("Не удалось проверить подтверждение — проверьте интернет и попробуйте снова")

    def show_verify_screen(notice=None):
        page.clean(); page.padding = 10
        _tc = "#FFFFFF" if page.theme_mode == ft.ThemeMode.DARK else "#2D3748"
        _sc = "#8B9BB4" if page.theme_mode == ft.ThemeMode.DARK else "#6B7280"
        notice_text = ft.Text(notice if notice else f"Мы отправили письмо с подтверждением на {current_email}.\nОткройте его и нажмите кнопку подтверждения, затем нажмите «Я подтвердил».\n\nЕсли письма нет — проверьте папки «Спам» и «Рассылки», оно может дойти с задержкой до пары минут.", size=15, color=_sc, text_align=ft.TextAlign.CENTER)
        btn_check = ft.Button("Я подтвердил", width=220, height=45, bgcolor=ft.Colors.BLUE_400, color="white")
        btn_resend = ft.TextButton("Отправить письмо заново")
        btn_exit = ft.TextButton("Выйти")

        async def verify_check(e):
            try:
                _ev = await get_email_verified()
            except Exception as ex:
                notice_text.value = str(ex); page.update(); return
            if _ev or await is_admin_approved() or (admin_uid and current_uid == admin_uid):
                build_main_layout()
                return
            notice_text.value = "Почта ещё не подтверждена. Проверьте письмо (и папки «Спам»/«Рассылки»), подтвердите и попробуйте ещё раз."
            page.update()

        async def resend_verify(e):
            ok, _verr = await send_verify_email()
            notice_text.value = "Письмо отправлено заново — проверьте почту (и папки «Спам»/«Рассылки»)." if ok else (_verr or "Не удалось отправить письмо. Попробуйте позже.")
            page.update()

        async def verify_logout(e):
            nonlocal active_chat_id, poll_generation
            poll_generation += 1
            active_chat_id = None
            await end_admin_session()
            await clear_session()
            show_login()

        btn_check.on_click = lambda e: page.run_task(verify_check, e)
        btn_resend.on_click = lambda e: page.run_task(resend_verify, e)
        btn_exit.on_click = lambda e: page.run_task(verify_logout, e)

        page.add(ft.SafeArea(ft.Container(content=ft.Column([ft.Text("Подтверждение почты", size=24, weight=ft.FontWeight.BOLD, color=_tc), ft.Container(height=10), notice_text, ft.Container(height=15), btn_check, ft.Container(height=5), btn_resend, btn_exit], horizontal_alignment=ft.CrossAxisAlignment.CENTER, alignment=ft.MainAxisAlignment.CENTER), alignment=ft.Alignment.CENTER, expand=True), expand=True))
        page.update()

    def show_maintenance():
        nonlocal active_chat_id, is_maintenance, poll_generation, maintenance_watch_running
        poll_generation += 1
        is_maintenance = True; active_chat_id = None
        page.clean(); page.padding = 10
        page.add(ft.SafeArea(ft.Container(content=ft.Column([
            ft.Text("🛠️", size=80),
            ft.Text("Технические работы.", size=28, weight=ft.FontWeight.BOLD),
            ft.Text("Скоро все починим!", size=20),
            ft.TextButton("Вход для администратора", on_click=lambda e: show_login()),
        ], alignment=ft.MainAxisAlignment.CENTER, horizontal_alignment=ft.CrossAxisAlignment.CENTER), alignment=ft.Alignment.CENTER, expand=True), expand=True))
        page.update()
        if not maintenance_watch_running:
            maintenance_watch_running = True
            page.run_task(maintenance_watch)

    async def maintenance_watch():
        # раз в 30 секунд проверяем, не закончились ли техработы
        nonlocal is_maintenance, maintenance_watch_running
        try:
            while is_maintenance:
                await asyncio.sleep(30)
                if not is_maintenance:
                    return
                try:
                    flag = await (await pyfetch(f"{DB_URL}/settings/maintenance.json", method="GET")).json()
                except Exception:
                    log.debug("maintenance_watch: нет связи с БД")
                    continue
                if flag not in [1, "1"]:
                    is_maintenance = False
                    show_login("Технические работы завершены — войдите снова.")
                    return
        finally:
            maintenance_watch_running = False

    async def maintenance_enabled():
        try:
            return (await (await pyfetch(f"{DB_URL}/settings/maintenance.json", method="GET")).json()) in [1, "1"]
        except Exception:
            return False

    async def maintenance_kick():
        nonlocal is_maintenance, active_chat_id, poll_generation
        if not await maintenance_enabled():
            return False
        if is_admin_account():
            return False
        await set_presence(current_uid, False)
        poll_generation += 1
        is_maintenance = True; active_chat_id = None
        await clear_session()
        reset_auth_state()
        show_maintenance()
        return True

    async def load_verified():
        try:
            _res = await get_req(f"{DB_URL}/settings/verified.json")
            if _res.status != 200:
                return
            raw = await _res.json()
        except Exception:
            return
        verified_uids.clear()
        verified_uids.update(parse_verified_uids(raw))

    NOTIFY_POLL_INTERVAL = 6.0
    NOTIFY_PEERS_REFRESH = 20.0
    NOTIFY_BATCH_LIMIT = 30

    def _notify_snack(text):
        try:
            page.snack_bar = ft.SnackBar(ft.Text(text))
            page.snack_bar.open = True
            page.update()
        except Exception:
            pass

    def _notification_options():
        opts = notify_state.get("options")
        if opts is None and ftn is not None:
            opts = ftn.NotificationOptions(
                android=ftn.AndroidOptions(
                    channel=ftn.NotificationChannel(
                        id="aiva_messages",
                        name="Сообщения",
                        description="Новые сообщения в Aiva",
                        importance=ftn.AndroidImportance.HIGH,
                    ),
                    priority=ftn.AndroidPriority.HIGH,
                ),
                ios=ftn.DarwinOptions(present_alert=True, present_sound=True, present_badge=True),
            )
            notify_state["options"] = opts
        return opts

    async def notifications_are_enabled():
        svc = notify_state.get("service")
        if svc is None:
            return False
        try:
            return bool(await svc.are_notifications_enabled())
        except Exception as ex:
            log.debug("are_notifications_enabled: %s", ex)
            return False

    async def _refresh_notify_sidebar():
        refresh = notify_state.get("refresh_sidebar")
        if refresh is not None:
            try:
                await refresh()
            except Exception as ex:
                log.debug("refresh_notify_sidebar: %s", ex)

    async def request_notification_permission(show_feedback=False):
        svc = notify_state.get("service")
        if svc is None:
            if show_feedback:
                _notify_snack("Уведомления недоступны на этом устройстве")
            return False
        try:
            ok = bool(await svc.request_permissions(alert=True, sound=True, badge=True))
        except Exception as ex:
            log.debug("request_permissions: %s", ex)
            ok = False
        notify_state["granted"] = ok
        await _refresh_notify_sidebar()
        if show_feedback:
            _notify_snack("Уведомления включены" if ok else "Не удалось включить уведомления — разрешите их в настройках браузера")
        return ok

    async def on_notify_button_click(e=None):
        svc = notify_state.get("service")
        if svc is None:
            _notify_snack("Уведомления недоступны на этом устройстве")
            return
        if notify_state.get("granted"):
            _notify_snack("Уведомления уже включены")
            return
        await request_notification_permission(show_feedback=True)

    async def fetch_notify_messages(chat_id):
        limit = NOTIFY_BATCH_LIMIT
        if chat_id == "global":
            url = f"{DB_URL}/messages.json?orderBy=%22%24key%22&limitToLast={limit}"
        else:
            key = dm_chat_key(current_uid, chat_id)
            url = f"{DB_URL}/dms/{key}/messages.json?orderBy=%22%24key%22&limitToLast={limit}"
        try:
            res = await get_req(url)
            if res.status != 200:
                return None
            return visible_messages_for(parse_messages(await res.json()), current_uid)
        except Exception as ex:
            log.debug("notify fetch %s: %s", chat_id, ex)
            return None

    async def discover_notify_peers():
        try:
            res = await get_req(f"{DB_URL}/users.json")
            if res.status != 200:
                return None
            all_users = await res.json() or {}
        except Exception as ex:
            log.debug("notify users: %s", ex)
            return None
        if not isinstance(all_users, dict):
            return set()
        found = set()
        for peer_uid in list(all_users.keys()):
            if not peer_uid or peer_uid == current_uid:
                continue
            try:
                r = await get_req(
                    f"{DB_URL}/dms/{dm_chat_key(current_uid, peer_uid)}/messages.json?shallow=true"
                )
                if r.status == 200 and await r.json():
                    found.add(peer_uid)
            except Exception:
                continue
        return found

    async def notifications_watch(session_epoch, watch_token):
        svc = notify_state.get("service")
        if svc is None:
            return
        notify_state["granted"] = await notifications_are_enabled()
        known = notify_state["known"]
        peers = set(notify_state.get("peers") or ())
        last_peers_refresh = 0.0
        while (
            notify_state.get("watch_token") == watch_token
            and notify_state.get("session") == session_epoch
            and current_uid
            and not is_maintenance
        ):
            now = time.monotonic()
            try:
                if not peers or now - last_peers_refresh >= NOTIFY_PEERS_REFRESH:
                    last_peers_refresh = now
                    discovered = await discover_notify_peers()
                    if discovered is not None:
                        peers = set(discovered)
                        for chat_id in list(known.keys()):
                            if chat_id != "global" and chat_id not in peers:
                                known.pop(chat_id, None)
                if active_chat_id and active_chat_id != "global":
                    peers.add(active_chat_id)
                notify_state["peers"] = set(peers)
                granted_now = await notifications_are_enabled()
                if granted_now != notify_state.get("granted"):
                    notify_state["granted"] = granted_now
                    await _refresh_notify_sidebar()
                if not notify_state.get("granted"):
                    await asyncio.sleep(NOTIFY_POLL_INTERVAL)
                    continue
                for chat_id in ["global"] + sorted(peers):
                    if (
                        notify_state.get("watch_token") != watch_token
                        or notify_state.get("session") != session_epoch
                        or not current_uid
                        or is_maintenance
                    ):
                        break
                    messages = await fetch_notify_messages(chat_id)
                    if messages is None:
                        continue
                    fresh = new_incoming_messages(known, chat_id, messages, current_uid)
                    if not fresh or not notify_state.get("granted"):
                        continue
                    if chat_id == active_chat_id and getattr(page, "app_visible", True):
                        continue
                    for msg in fresh[:5]:
                        title, body = notification_text(msg, chat_id)
                        nav_title = "Общий чат" if chat_id == "global" else str(
                            msg.get("user") or title or "Диалог"
                        )
                        payload = json.dumps(
                            {"chat_id": chat_id, "title": nav_title}, ensure_ascii=False
                        )
                        nid = notify_state["next_id"]
                        notify_state["next_id"] = 1 if nid >= 2_000_000_000 else nid + 1
                        try:
                            await svc.show(
                                nid,
                                title=title,
                                body=body,
                                payload=payload,
                                options=_notification_options(),
                            )
                        except Exception as ex:
                            log.debug("notification show: %s", ex)
            except Exception as ex:
                log.debug("notifications_watch: %s", ex)
            await asyncio.sleep(NOTIFY_POLL_INTERVAL)

    async def load_admin_uid():
        nonlocal admin_uid
        try:
            _res = await get_req(f"{DB_URL}/settings/admin_uid.json")
            _au = await _res.json() if _res.status == 200 else ""
            admin_uid = str(_au or "")
        except Exception:
            admin_uid = ""

    async def is_admin_approved():
        # ручное подтверждение входа: uid в settings/verified (галочка) или
        # одобренная заявка (открывает вход, но не выдаёт галочку)
        try:
            _res = await get_req(f"{DB_URL}/settings/verified.json")
            if _res.status == 200 and current_uid in parse_verified_uids(await _res.json()):
                return True
        except Exception:
            pass
        try:
            _req = await get_req(f"{DB_URL}/verify_requests/{current_uid}.json")
            if _req.status == 200:
                return is_verify_request_approved(await _req.json())
        except Exception:
            pass
        return False

    def is_admin_session_active():
        return bool(
            admin_uid
            and current_uid
            and admin_uid == current_uid
            and admin_session_uid == current_uid
            and admin_session_until > time.time()
        )

    async def create_admin_session(key):
        nonlocal admin_session_until, admin_session_uid
        key = (key or "").strip()
        if not key:
            raise Exception("Введите админ-ключ")
        if not admin_uid or current_uid != admin_uid:
            raise Exception("Только администратор может открыть админ-режим")
        payload = admin_session_payload(key)
        res = await put_req(f"{DB_URL}/admin_sessions/{current_uid}.json", payload)
        if res.status != 200:
            detail = ""
            try:
                detail = str((await res.json()).get("error") or "")
            except Exception:
                detail = ""
            if res.status in (401, 403):
                raise Exception("Неверный админ-ключ или нет прав")
            raise Exception(f"Не удалось открыть админ-сессию: {detail or res.status}")
        admin_session_until = payload["expires_at"] / 1000.0
        admin_session_uid = current_uid

    async def end_admin_session():
        nonlocal admin_session_until, admin_session_uid
        uid = current_uid
        admin_session_until = 0.0
        admin_session_uid = ""
        if uid:
            try:
                await delete_req(f"{DB_URL}/admin_sessions/{uid}.json")
            except Exception as ex:
                log.debug("end_admin_session: %s", ex)

    async def ask_admin_key(reason=None):
        if is_admin_session_active():
            return True
        loop = asyncio.get_running_loop()
        fut = loop.create_future()
        key_field = ft.TextField(label="Админ-ключ", password=True, can_reveal_password=True)
        err_text = ft.Text("", color=ft.Colors.RED_400, size=12, visible=False)

        def close(result):
            try:
                dlg.open = False
                if dlg in page.overlay:
                    page.overlay.remove(dlg)
                page.update()
            except Exception:
                pass
            if not fut.done():
                fut.set_result(result)

        async def submit(e):
            try:
                await create_admin_session(key_field.value)
            except Exception as ex:
                err_text.value = str(ex)
                err_text.visible = True
                try:
                    page.update()
                except Exception:
                    pass
                return
            close(True)

        def cancel(e):
            close(False)

        dlg = ft.AlertDialog(
            title=ft.Text("Админ-доступ"),
            content=ft.Column([
                ft.Text(reason or "Введите админ-ключ. Он не сохраняется на устройстве.", size=14),
                key_field,
                err_text,
            ], tight=True),
            actions=[
                ft.TextButton("Отмена", on_click=cancel),
                ft.Button("Открыть", on_click=lambda e: page.run_task(submit, e)),
            ],
        )
        key_field.on_submit = lambda e: page.run_task(submit, e)
        page.overlay.append(dlg)
        dlg.open = True
        page.update()
        return await fut

    def show_login(error_msg=None):
        nonlocal is_maintenance
        is_maintenance = False
        reset_auth_state()
        page.clean(); page.padding = 10
        
        email_input = ft.TextField(label="Email", width=300)
        pass_input = ft.TextField(label="Пароль", password=True, can_reveal_password=True, width=300)
        loading_ring = ft.ProgressRing(visible=False, width=40, height=40)
        btn_login = ft.Button("Войти", width=140, height=45)
        btn_register = ft.Button("Регистрация", width=140, height=45)
        error_banner = ft.Container(content=ft.Text(error_msg if error_msg else "", color=ft.Colors.WHITE, text_align=ft.TextAlign.CENTER, size=14), bgcolor=ft.Colors.RED_400, padding=10, border_radius=8, visible=bool(error_msg), width=300)

        def show_error(msg):
            error_banner.content.value = msg; error_banner.visible = True; page.update()

        async def do_login(e):
            nonlocal user_info, current_email, current_uid, current_name
            try:
                res = await post_req(f"https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key={API_KEY}", {"email": email_input.value, "password": pass_input.value, "returnSecureToken": True})
                if res.status != 200:
                    code = (await res.json()).get("error", {}).get("message", "")
                    if code == "USER_DISABLED": raise Exception("Аккаунт заблокирован, обратитесь к администратору!")
                    elif code in ["INVALID_PASSWORD", "EMAIL_NOT_FOUND", "INVALID_LOGIN_CREDENTIALS"]: raise Exception("Неверный email или пароль")
                    else: raise Exception(f"Ошибка: {code}")
                
                data = await res.json()
                user_info, current_email, current_uid = data, data['email'], data['localId']
                u_data = await (await get_req(f"{DB_URL}/users/{current_uid}.json")).json()
                current_name = u_data["display_name"] if u_data and "display_name" in u_data else current_email.split("@")[0]
                await load_admin_uid()
                if await maintenance_enabled() and not is_admin_account():
                    reset_auth_state()
                    show_maintenance()
                    return
                await save_session(data['refreshToken'], current_email, current_uid, current_name)
                await load_verified()
                if not (await get_email_verified() or await is_admin_approved() or (admin_uid and current_uid == admin_uid)):
                    show_verify_screen()
                    return
                build_main_layout()
            except Exception as ex: show_error(str(ex))
            finally:
                try:
                    if loading_ring.page is not None:
                        loading_ring.visible = False; btn_login.disabled = False; btn_register.disabled = False; email_input.disabled = False; pass_input.disabled = False; page.update()
                except RuntimeError:
                    log.debug("auth: экран уже перестроен")

        async def do_register(e):
            nonlocal user_info, current_email, current_uid, current_name
            if await maintenance_enabled():
                show_maintenance()
                return
            try:
                await check_email_real(email_input.value)
                res = await post_req(f"https://identitytoolkit.googleapis.com/v1/accounts:signUp?key={API_KEY}", {"email": email_input.value, "password": pass_input.value, "returnSecureToken": True})
                if res.status != 200: raise Exception((await res.json()).get("error", {}).get("message", "Ошибка регистрации"))
                
                data = await res.json()
                user_info, current_email, current_uid = data, data['email'], data['localId']
                current_name = current_email.split("@")[0]
                
                await put_req(f"{DB_URL}/users/{current_uid}.json", {"display_name": current_name, "email": current_email})
                await save_session(data['refreshToken'], current_email, current_uid, current_name)
                await load_admin_uid()
                await load_verified()
                _vok, _verr = await send_verify_email()
                show_verify_screen(_verr if not _vok else None)
            except Exception as ex: show_error(str(ex))
            finally:
                try:
                    if loading_ring.page is not None:
                        loading_ring.visible = False; btn_login.disabled = False; btn_register.disabled = False; email_input.disabled = False; pass_input.disabled = False; page.update()
                except RuntimeError:
                    log.debug("auth: экран уже перестроен")

        def _login_click(e):
            error_banner.visible = False
            loading_ring.visible = True
            btn_login.disabled = True; btn_register.disabled = True
            email_input.disabled = True; pass_input.disabled = True
            page.update(); page.run_task(do_login, e)

        def _register_click(e):
            error_banner.visible = False
            loading_ring.visible = True
            btn_login.disabled = True; btn_register.disabled = True
            email_input.disabled = True; pass_input.disabled = True
            page.update(); page.run_task(do_register, e)

        btn_login.on_click = _login_click
        btn_register.on_click = _register_click

        page.add(ft.SafeArea(ft.Container(content=ft.Column([ft.Text("Вход в Aiva", size=28, weight=ft.FontWeight.BOLD), ft.Container(height=20), email_input, ft.Container(height=10), pass_input, ft.Container(height=10), error_banner, ft.Container(height=10), ft.Row([btn_login, btn_register], alignment=ft.MainAxisAlignment.CENTER, spacing=10), ft.Container(height=20), loading_ring], alignment=ft.MainAxisAlignment.CENTER, horizontal_alignment=ft.CrossAxisAlignment.CENTER), alignment=ft.Alignment.CENTER, expand=True), expand=True))
        page.update()

    async def check_session():
        if is_maintenance: return False
        if not user_info or "idToken" not in user_info: return False
        try:
            res = await post_req(f"https://identitytoolkit.googleapis.com/v1/accounts:lookup?key={API_KEY}", {"idToken": user_info["idToken"]})
            if res.status == 200:
                data = await res.json()
                users = data.get("users") or []
                if not users: return False
                return not users[0].get("disabled", False)
            if res.status == 400 and user_info.get("refreshToken"):
                r = await post_req(f"https://securetoken.googleapis.com/v1/token?key={API_KEY}", {"grant_type": "refresh_token", "refresh_token": user_info["refreshToken"]})
                if r.status == 200:
                    _nd = await r.json()
                    user_info["idToken"] = _nd["id_token"]
                    if _nd.get("refresh_token"):
                        user_info["refreshToken"] = _nd["refresh_token"]
                        _s = await load_session()
                        if _s: await save_session(_nd["refresh_token"], _s["email"], _s["uid"], _s["name"])
                    return True
            return False
        except Exception:
            return True

    def build_main_layout():
        try:
            page.clean(); page.padding = 0
            
            sidebar = ft.Column(spacing=0, scroll=ft.ScrollMode.AUTO, expand=True)
            sidebar_container = ft.Container(
                content=sidebar,
                left=0, top=0, bottom=0, width=260,
                bgcolor="#1C2541" if page.theme_mode == ft.ThemeMode.DARK else "#F7F8FA",
                clip_behavior=ft.ClipBehavior.HARD_EDGE,
                shadow=ft.BoxShadow(blur_radius=16, color=ft.Colors.with_opacity(0.35, ft.Colors.BLACK)),
            )
            chat_area = ft.Container(left=0, top=0, right=0, bottom=0)
            scrim = ft.Container(
                left=0, top=0, right=0, bottom=0,
                bgcolor=ft.Colors.with_opacity(0.45, ft.Colors.BLACK),
                visible=False,
            )

            sidebar_open = True
            is_mobile = False

            def apply_layout(update=True):
                nonlocal is_mobile, sidebar_open
                width = page.width or 1200
                now_mobile = width < 700
                if now_mobile != is_mobile:
                    is_mobile = now_mobile
                    sidebar_open = not is_mobile
                if is_mobile:
                    chat_area.left = 0
                    sidebar_container.width = min(300, max(240, int(width * 0.82)))
                    sidebar_container.visible = sidebar_open
                    scrim.visible = sidebar_open
                else:
                    chat_area.left = 261 if sidebar_open else 0
                    sidebar_container.width = 260
                    sidebar_container.visible = sidebar_open
                    scrim.visible = False
                if update:
                    page.update()

            def toggle_sidebar(e=None):
                nonlocal sidebar_open
                sidebar_open = not sidebar_open
                apply_layout()

            def close_sidebar(e=None):
                nonlocal sidebar_open
                if not sidebar_open:
                    return
                sidebar_open = False
                apply_layout()

            def close_sidebar_if_mobile():
                if is_mobile and sidebar_open:
                    close_sidebar()

            scrim.on_click = close_sidebar
            
            active_chat_title = ft.Text("Общий чат", size=18, weight=ft.FontWeight.BOLD, expand=True)
            chat_list = ft.ListView(expand=True, spacing=10, auto_scroll=True)
            new_message = ft.TextField(hint_text="Сообщение...", expand=True, border_radius=20)
            send_button = ft.IconButton(icon=ft.Icons.SEND, icon_color=ft.Colors.BLUE)
            attach_button = ft.IconButton(
                icon=ft.Icons.IMAGE_OUTLINED,
                tooltip="Прикрепить фото или видео",
                action=ft.PickFiles(
                    image_picker,
                    dialog_title="Выберите фото или видео",
                    file_type=ft.FilePickerFileType.MEDIA,
                    allow_multiple=False,
                    with_data=True,
                    compression_quality=80,
                ),
            )
            attach_file_button = ft.IconButton(
                icon=ft.Icons.ATTACH_FILE,
                tooltip="Прикрепить файл",
                action=ft.PickFiles(
                    file_picker,
                    dialog_title="Выберите файл",
                    file_type=ft.FilePickerFileType.ANY,
                    allow_multiple=False,
                    with_data=True,
                ),
            )
            sticker_button = ft.IconButton(
                icon=ft.Icons.EMOJI_EMOTIONS_OUTLINED,
                tooltip="Стикеры",
                on_click=lambda e: open_sticker_picker(e),
            )
            pending_image = None
            pending_sticker = None
            pending_file = None
            pending_video = None
            image_preview_image = ft.Image(
                src="",
                width=64,
                height=64,
                fit=ft.BoxFit.COVER,
                border_radius=8,
            )
            image_preview_text = ft.Text("", size=12)
            image_preview = ft.Container(
                visible=False,
                content=ft.Row([
                    image_preview_image,
                    ft.Container(content=image_preview_text, expand=True),
                    ft.IconButton(
                        icon=ft.Icons.CLOSE,
                        icon_size=16,
                        tooltip="Убрать изображение",
                        on_click=lambda e: clear_pending_image(),
                    ),
                ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                padding=ft.Padding.symmetric(horizontal=8, vertical=4),
            )
            sticker_preview_image = ft.Image(
                src="",
                width=64,
                height=64,
                fit=ft.BoxFit.CONTAIN,
            )
            sticker_preview_text = ft.Text("", size=12)
            sticker_preview = ft.Container(
                visible=False,
                content=ft.Row([
                    sticker_preview_image,
                    ft.Container(content=sticker_preview_text, expand=True),
                    ft.IconButton(
                        icon=ft.Icons.CLOSE,
                        icon_size=16,
                        tooltip="Убрать стикер",
                        on_click=lambda e: clear_pending_sticker(),
                    ),
                ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                padding=ft.Padding.symmetric(horizontal=8, vertical=4),
            )
            file_preview_text = ft.Text("", size=12, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS, no_wrap=False)
            file_preview = ft.Container(
                visible=False,
                content=ft.Row([
                    ft.Icon(ft.Icons.INSERT_DRIVE_FILE_OUTLINED, size=24),
                    ft.Container(content=file_preview_text, expand=True),
                    ft.IconButton(
                        icon=ft.Icons.CLOSE,
                        icon_size=16,
                        tooltip="Убрать файл",
                        on_click=lambda e: clear_pending_file(),
                    ),
                ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                padding=ft.Padding.symmetric(horizontal=8, vertical=4),
            )
            video_preview_text = ft.Text("", size=12, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS, no_wrap=False)
            video_preview = ft.Container(
                visible=False,
                content=ft.Row([
                    ft.Icon(ft.Icons.VIDEO_FILE_OUTLINED, size=24),
                    ft.Container(content=video_preview_text, expand=True),
                    ft.IconButton(
                        icon=ft.Icons.CLOSE,
                        icon_size=16,
                        tooltip="Убрать видео",
                        on_click=lambda e: clear_pending_video(),
                    ),
                ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                padding=ft.Padding.symmetric(horizontal=8, vertical=4),
            )

            presence_task = None
            presence_stopped = False

            async def presence_heartbeat():
                while not presence_stopped and user_info and current_uid:
                    await set_presence(current_uid, True)
                    await asyncio.sleep(PRESENCE_HEARTBEAT_SECONDS)

            def start_presence():
                nonlocal presence_task, presence_stopped
                presence_stopped = False
                if presence_task is None or getattr(presence_task, "done", lambda: False)():
                    presence_task = page.run_task(presence_heartbeat)

            async def stop_presence(mark_offline=True):
                nonlocal presence_task, presence_stopped
                presence_stopped = True
                if presence_task is not None:
                    try:
                        presence_task.cancel()
                    except Exception as ex:
                        log.debug("stop_presence: %s", ex)
                    presence_task = None
                if mark_offline:
                    await set_presence(current_uid, False)

            async def presence_connect():
                start_presence()

            async def presence_disconnect():
                await stop_presence(True)

            reply_target = None
            reply_text = ft.Text("", size=13, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS, no_wrap=False)
            reply_bar = ft.Container(
                content=ft.Row([
                    ft.Icon(ft.Icons.REPLY, size=16),
                    ft.Container(content=reply_text, expand=True),
                    ft.IconButton(icon=ft.Icons.CLOSE, icon_size=16, tooltip="Отменить ответ", on_click=lambda e: clear_reply()),
                ], spacing=4, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                visible=False,
                padding=ft.Padding.symmetric(horizontal=8, vertical=2),
            )

            def clear_reply(e=None):
                nonlocal reply_target
                reply_target = None
                reply_text.value = ""
                reply_bar.visible = False
                page.update()

            def _reset_pending_image():
                nonlocal pending_image
                pending_image = None
                image_preview.visible = False
                image_preview_image.src = ""
                image_preview_text.value = ""

            def clear_pending_image(e=None):
                _reset_pending_image()
                page.update()

            def _reset_pending_sticker():
                nonlocal pending_sticker
                pending_sticker = None
                sticker_preview.visible = False
                sticker_preview_image.src = ""
                sticker_preview_text.value = ""

            def clear_pending_sticker(e=None):
                _reset_pending_sticker()
                page.update()

            def _reset_pending_file():
                nonlocal pending_file
                pending_file = None
                file_preview.visible = False
                file_preview_text.value = ""

            def clear_pending_file(e=None):
                _reset_pending_file()
                page.update()

            def _reset_pending_video():
                nonlocal pending_video
                pending_video = None
                video_preview.visible = False
                video_preview_text.value = ""

            def clear_pending_video(e=None):
                _reset_pending_video()
                page.update()

            def pick_sticker(sticker_id):
                nonlocal pending_sticker
                sticker = STICKERS.get(sticker_id)
                if not sticker:
                    return
                _reset_pending_image()
                _reset_pending_file()
                _reset_pending_video()
                pending_sticker = sticker_id
                sticker_preview_image.src = sticker["asset"]
                sticker_preview_text.value = f"Стикер: {sticker['label']}"
                sticker_preview.visible = True
                sticker_dialog.open = False
                page.update()

            def close_sticker_picker(e=None):
                sticker_dialog.open = False
                page.update()

            def open_sticker_picker(e=None):
                sticker_dialog.open = True
                page.update()

            sticker_cells = [
                ft.Container(
                    content=ft.Column([
                        ft.Image(
                            src=meta["asset"],
                            width=64,
                            height=64,
                            fit=ft.BoxFit.CONTAIN,
                            semantics_label=meta["label"],
                        ),
                        ft.Text(
                            meta["label"], size=10, no_wrap=True,
                            overflow=ft.TextOverflow.ELLIPSIS,
                            text_align=ft.TextAlign.CENTER, width=68,
                        ),
                    ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=2, tight=True),
                    width=78,
                    padding=4,
                    border_radius=12,
                    ink=True,
                    on_click=lambda e, sticker_id=sid: pick_sticker(sticker_id),
                )
                for sid, meta in STICKERS.items()
            ]
            sticker_dialog = ft.AlertDialog(
                title=ft.Text("Стикеры"),
                content=ft.Column(
                    [ft.Row(
                        sticker_cells,
                        wrap=True,
                        spacing=8,
                        run_spacing=8,
                        alignment=ft.MainAxisAlignment.CENTER,
                    )],
                    spacing=8,
                    tight=True,
                    scroll=ft.ScrollMode.AUTO,
                ),
                actions=[ft.TextButton("Закрыть", on_click=close_sticker_picker)],
                inset_padding=ft.Padding.symmetric(horizontal=12, vertical=24),
                content_padding=ft.Padding.symmetric(horizontal=8, vertical=8),
            )
            page.overlay.append(sticker_dialog)

            async def on_image_picked(e):
                nonlocal pending_image, pending_video
                files = getattr(e, "files", None) or []
                if not files:
                    return
                picked = files[0]
                chat_id = active_chat_id
                picked_name = str(getattr(picked, "name", None) or "")
                picked_mime = str(
                    getattr(picked, "mime_type", None) or getattr(picked, "type", None) or ""
                ).lower()
                picked_ext = picked_name.rsplit(".", 1)[-1].lower() if "." in picked_name else ""
                is_video = picked_mime.startswith("video/") or picked_ext in VIDEO_EXTENSION_MIMES
                try:
                    raw = getattr(picked, "bytes", None)
                    if not raw:
                        raise ValueError("Не удалось прочитать выбранный файл.")
                    if is_video:
                        video_payload = await asyncio.to_thread(
                            make_video_payload, raw, picked_name or None, picked_mime or None,
                        )
                        data_url = None
                    else:
                        data_url = make_image_data_url(raw)
                        video_payload = None
                except Exception as ex:
                    log.debug("media pick: %s", ex)
                    page.snack_bar = ft.SnackBar(ft.Text(str(ex) or "Не удалось обработать файл."))
                    page.snack_bar.open = True
                    page.update()
                    return
                if not chat_id or active_chat_id != chat_id:
                    return
                _reset_pending_sticker()
                _reset_pending_file()
                if is_video:
                    _reset_pending_image()
                    pending_video = video_payload
                    video_preview_text.value = (
                        f"Видео: {video_payload['name']} (~{format_file_size(video_payload['size'])})"
                    )
                    video_preview.visible = True
                else:
                    _reset_pending_video()
                    pending_image = data_url
                    image_preview_image.src = data_url
                    image_preview_text.value = f"Изображение готово к отправке (~{max(1, len(data_url) // 1024)} КБ)"
                    image_preview.visible = True
                page.update()

            image_picker.on_result = lambda e: page.run_task(on_image_picked, e)

            async def on_file_picked(e):
                nonlocal pending_file
                files = getattr(e, "files", None) or []
                if not files:
                    return
                picked = files[0]
                chat_id = active_chat_id
                try:
                    raw = getattr(picked, "bytes", None)
                    if not raw:
                        raise ValueError("Не удалось прочитать выбранный файл.")
                    file_payload = await asyncio.to_thread(make_file_payload, raw, getattr(picked, "name", None))
                except Exception as ex:
                    log.debug("file pick: %s", ex)
                    page.snack_bar = ft.SnackBar(ft.Text(str(ex) or "Не удалось подготовить файл."))
                    page.snack_bar.open = True
                    page.update()
                    return
                if not chat_id or active_chat_id != chat_id:
                    return
                _reset_pending_image()
                _reset_pending_sticker()
                _reset_pending_video()
                pending_file = file_payload
                file_preview_text.value = (
                    f"Файл: {file_payload['name']} (~{format_file_size(file_payload['size'])})"
                )
                file_preview.visible = True
                page.update()

            file_picker.on_result = lambda e: page.run_task(on_file_picked, e)

            async def save_image(message_id, image_raw):
                prepared = image_download_data(image_raw, message_id)
                if not prepared:
                    page.snack_bar = ft.SnackBar(ft.Text("Не удалось подготовить изображение к скачиванию."))
                    page.snack_bar.open = True
                    page.update()
                    return
                file_bytes, file_name = prepared
                try:
                    saved_to = await image_picker.save_file(
                        dialog_title="Сохранить изображение",
                        file_name=file_name,
                        file_type=ft.FilePickerFileType.IMAGE,
                        src_bytes=file_bytes,
                    )
                except Exception as ex:
                    log.debug("image save: %s", ex)
                    page.snack_bar = ft.SnackBar(ft.Text("Не удалось сохранить изображение. Попробуйте ещё раз."))
                    page.snack_bar.open = True
                    page.update()
                    return
                if saved_to:
                    result_text = "Изображение сохранено"
                elif page.web:
                    result_text = "Скачивание изображения началось"
                else:
                    return
                page.snack_bar = ft.SnackBar(ft.Text(result_text))
                page.snack_bar.open = True
                page.update()

            async def save_video(message_id, video_raw):
                prepared = video_download_data(video_raw, message_id)
                if not prepared:
                    page.snack_bar = ft.SnackBar(ft.Text("Не удалось подготовить видео к скачиванию."))
                    page.snack_bar.open = True
                    page.update()
                    return
                video_bytes, file_name = prepared
                try:
                    saved_to = await image_picker.save_file(
                        dialog_title="Сохранить видео",
                        file_name=file_name,
                        file_type=ft.FilePickerFileType.VIDEO,
                        src_bytes=video_bytes,
                    )
                except Exception as ex:
                    log.debug("video save: %s", ex)
                    page.snack_bar = ft.SnackBar(ft.Text("Не удалось сохранить видео. Попробуйте ещё раз."))
                    page.snack_bar.open = True
                    page.update()
                    return
                if saved_to:
                    result_text = "Видео сохранено"
                elif page.web:
                    result_text = "Скачивание видео началось"
                else:
                    return
                page.snack_bar = ft.SnackBar(ft.Text(result_text))
                page.snack_bar.open = True
                page.update()

            async def save_file(message_id, file_raw):
                prepared = file_download_data(file_raw, message_id)
                if not prepared:
                    page.snack_bar = ft.SnackBar(ft.Text("Не удалось подготовить файл к скачиванию."))
                    page.snack_bar.open = True
                    page.update()
                    return
                file_bytes, file_name = prepared
                try:
                    saved_to = await file_picker.save_file(
                        dialog_title="Сохранить файл",
                        file_name=file_name,
                        file_type=ft.FilePickerFileType.ANY,
                        src_bytes=file_bytes,
                    )
                except Exception as ex:
                    log.debug("file save: %s", ex)
                    page.snack_bar = ft.SnackBar(ft.Text("Не удалось сохранить файл. Попробуйте ещё раз."))
                    page.snack_bar.open = True
                    page.update()
                    return
                if saved_to:
                    result_text = "Файл сохранён"
                elif page.web:
                    result_text = "Скачивание файла началось"
                else:
                    return
                page.snack_bar = ft.SnackBar(ft.Text(result_text))
                page.snack_bar.open = True
                page.update()

            def start_reply(message_id, user, text):
                nonlocal reply_target
                if not message_id:
                    return
                reply_target = make_reply_payload(message_id, user, text)
                reply_text.value = f"Ответ для {reply_target['user']}: {reply_target['text']}"
                reply_bar.visible = True
                page.update()

            async def toggle_reaction(message_id, reaction, data):
                if not message_id or reaction not in REACTION_EMOJIS:
                    return
                if await maintenance_kick():
                    return
                current = normalize_reactions((data or {}).get("reactions"))
                url = message_reaction_path(
                    messages_path(DB_URL, active_chat_id, current_uid),
                    message_id, reaction, current_uid,
                ) + ".json"
                try:
                    if current_uid in current.get(reaction, []):
                        res = await delete_req(url)
                    else:
                        res = await put_req(url, True)
                    if res.status not in (200, 204):
                        raise Exception(f"HTTP {res.status}")
                    reactions_map = data.setdefault("reactions", {}) if isinstance(data, dict) else {}
                    if not isinstance(reactions_map, dict):
                        reactions_map = {}
                        if isinstance(data, dict):
                            data["reactions"] = reactions_map
                    users = reactions_map.get(reaction)
                    if current_uid in current.get(reaction, []):
                        if isinstance(users, dict):
                            users.pop(current_uid, None)
                            if not users:
                                reactions_map.pop(reaction, None)
                    else:
                        if not isinstance(users, dict):
                            users = {}
                            reactions_map[reaction] = users
                        users[current_uid] = True
                except Exception:
                    log.exception("Не удалось изменить реакцию")
                    page.snack_bar = ft.SnackBar(ft.Text("Не удалось поставить реакцию. Проверьте интернет."))
                    page.snack_bar.open = True
                    page.update()

            async def delete_message_for_everyone(message_id):
                chat_id = active_chat_id
                if not message_id or not chat_id:
                    return
                try:
                    url = f"{messages_path(DB_URL, chat_id, current_uid)}/{message_id}.json"
                    res = await delete_req(url)
                    if res.status not in (200, 204):
                        raise Exception(str(res.status))
                except Exception:
                    log.exception("Не удалось удалить сообщение у всех")
                    page.snack_bar = ft.SnackBar(ft.Text("Не удалось удалить сообщение. Проверьте интернет."))
                    page.snack_bar.open = True
                    page.update()
                    return

            async def delete_message_for_self(message_id):
                chat_id = active_chat_id
                if not message_id or not chat_id or not current_uid:
                    return
                try:
                    db_path = messages_path(DB_URL, chat_id, current_uid)
                    url = f"{message_deleted_for_path(db_path, message_id, current_uid)}.json"
                    res = await put_req(url, True)
                    if res.status not in (200, 204):
                        raise Exception(str(res.status))
                except Exception:
                    log.exception("Не удалось удалить сообщение у себя")
                    page.snack_bar = ft.SnackBar(ft.Text("Не удалось удалить сообщение. Проверьте интернет."))
                    page.snack_bar.open = True
                    page.update()
                    return

            def create_bubble(data, users_map=None, online_map=None):
                _u = (users_map or {}).get(data.get('uid'), {}) if data.get('uid') else {}
                nick = (_u or {}).get('display_name') or data.get('user', 'Гость')
                is_own = (data.get('uid') == current_uid)
                time_str = format_message_time(data.get('timestamp'))
                bg, txt_color, border = ("#FFA500", "black", None) if is_own else ("#1C2541", "white", ft.Border.all(1, "#FFA500")) if page.theme_mode == ft.ThemeMode.DARK else ("#5A67D8", "white", None) if is_own else ("white", "black", ft.Border.all(1, "#9F7AEA"))
                nick_controls = [ft.Text(nick, size=12, weight=ft.FontWeight.BOLD, color=txt_color)]
                if data.get('uid') in verified_uids: nick_controls.append(ft.Image(src=VERIFIED_BADGE_B64, width=14, height=14))
                nick_wrap = ft.Row(nick_controls, spacing=3, tight=True)
                is_online = bool((online_map or {}).get(data.get('uid')))
                status_color = ("#15803D" if is_online else "#6B7280") if txt_color == "black" else ("#4ADE80" if is_online else "#CBD5E1")
                msg_id = data.get('_id', '')
                reactions = normalize_reactions(data.get('reactions'))
                reply = normalize_reply(data.get('reply_to'))
                content_controls = [
                    nick_wrap,
                    ft.Text("в сети" if is_online else "оффлайн", size=10, color=status_color),
                ]
                if reply:
                    content_controls.append(ft.Container(
                        content=ft.Text(
                            f"↪ {reply['user'] or 'Сообщение'}: {reply['text']}",
                            size=12, color=txt_color, italic=True, no_wrap=False,
                        ),
                        border=ft.Border.only(left=ft.BorderSide(2, txt_color)),
                        padding=ft.Padding.only(left=6, top=2, bottom=2),
                    ))
                img_src = normalize_image_data_url(data.get('image'))
                if img_src:
                    content_controls.append(ft.Image(
                        src=img_src,
                        width=260,
                        fit=ft.BoxFit.CONTAIN,
                        border_radius=10,
                        error_content=ft.Text("Не удалось показать изображение", size=12, color=txt_color),
                    ))
                sticker_id = normalize_sticker_id(data.get('sticker'))
                if sticker_id:
                    sticker = STICKERS[sticker_id]
                    content_controls.append(ft.Image(
                        src=sticker["asset"],
                        width=160,
                        height=160,
                        fit=ft.BoxFit.CONTAIN,
                        semantics_label=sticker["label"],
                        error_content=ft.Text("Не удалось показать стикер", size=12, color=txt_color),
                    ))
                file_info = normalize_file_payload(data.get('file'))
                if file_info:
                    content_controls.append(ft.Container(
                        content=ft.Row([
                            ft.Icon(ft.Icons.INSERT_DRIVE_FILE_OUTLINED, size=28, color=txt_color),
                            ft.Container(
                                content=ft.Column([
                                    ft.Text(
                                        file_info["name"], size=13, weight=ft.FontWeight.BOLD,
                                        color=txt_color, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS,
                                        no_wrap=False,
                                    ),
                                    ft.Text(
                                        format_file_size(file_info["size"]), size=11,
                                        color=txt_color, opacity=0.8,
                                    ),
                                ], spacing=0, tight=True),
                                expand=True,
                            ),
                            ft.IconButton(
                                icon=ft.Icons.DOWNLOAD, icon_size=18, width=36, height=36,
                                tooltip="Скачать файл", icon_color=txt_color,
                                on_click=lambda e, mid=msg_id, f=file_info: page.run_task(save_file, mid, f),
                            ),
                        ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                        bgcolor=ft.Colors.with_opacity(0.12, txt_color),
                        border_radius=10,
                        padding=ft.Padding.symmetric(horizontal=8, vertical=6),
                    ))
                video_info = normalize_video_payload(data.get('video'))
                if video_info:
                    content_controls.append(ft.Container(
                        content=ft.Row([
                            ft.Icon(ft.Icons.VIDEO_FILE_OUTLINED, size=28, color=txt_color),
                            ft.Container(
                                content=ft.Column([
                                    ft.Text(
                                        video_info["name"], size=13, weight=ft.FontWeight.BOLD,
                                        color=txt_color, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS,
                                        no_wrap=False,
                                    ),
                                    ft.Text(
                                        f"Видео · {format_file_size(video_info['size'])}", size=11,
                                        color=txt_color, opacity=0.8,
                                    ),
                                ], spacing=0, tight=True),
                                expand=True,
                            ),
                            ft.IconButton(
                                icon=ft.Icons.DOWNLOAD, icon_size=18, width=36, height=36,
                                tooltip="Скачать видео", icon_color=txt_color,
                                on_click=lambda e, mid=msg_id, v=video_info: page.run_task(save_video, mid, v),
                            ),
                        ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                        bgcolor=ft.Colors.with_opacity(0.12, txt_color),
                        border_radius=10,
                        padding=ft.Padding.symmetric(horizontal=8, vertical=6),
                    ))
                text_value = str(data.get('text') or '')
                hide_fallback = (
                    (img_src and text_value.strip() == IMAGE_TEXT_FALLBACK)
                    or (sticker_id and text_value.strip() == STICKER_TEXT_FALLBACK)
                    or (file_info and text_value.strip() == FILE_TEXT_FALLBACK)
                    or (video_info and text_value.strip() == VIDEO_TEXT_FALLBACK)
                )
                if text_value and not hide_fallback:
                    content_controls.append(ft.Text(text_value, size=16, color=txt_color, no_wrap=False))
                footer_controls = [ft.Text(time_str, size=10, color=txt_color, opacity=0.8)]
                if img_src:
                    footer_controls.append(ft.IconButton(
                        icon=ft.Icons.DOWNLOAD, icon_size=16, width=32, height=32,
                        tooltip="Скачать изображение", icon_color=txt_color,
                        on_click=lambda e, mid=msg_id, raw=img_src: page.run_task(save_image, mid, raw),
                    ))
                delete_items = []
                if is_own:
                    delete_items.append(ft.PopupMenuItem(
                        content=ft.Text("Удалить у всех"),
                        on_click=lambda e, mid=msg_id: page.run_task(delete_message_for_everyone, mid),
                    ))
                delete_items.append(ft.PopupMenuItem(
                    content=ft.Text("Удалить у себя"),
                    on_click=lambda e, mid=msg_id: page.run_task(delete_message_for_self, mid),
                ))
                footer_controls.extend([
                    ft.IconButton(
                        icon=ft.Icons.REPLY, icon_size=16, width=32, height=32, tooltip="Ответить",
                        on_click=lambda e, mid=msg_id, u=nick, t=text_value: start_reply(mid, u, t),
                    ),
                    ft.PopupMenuButton(
                        icon=ft.Icons.ADD_REACTION, icon_size=16, tooltip="Реакция",
                        items=[
                            ft.PopupMenuItem(
                                content=ft.Text(f"{emoji} {name}"),
                                on_click=lambda e, mid=msg_id, r=name, m=data: page.run_task(toggle_reaction, mid, r, m),
                            )
                            for name, emoji in REACTION_EMOJIS.items()
                        ],
                    ),
                    ft.PopupMenuButton(
                        icon=ft.Icons.DELETE_OUTLINE, icon_size=16, tooltip="Удалить",
                        items=delete_items,
                    ),
                ])
                content_controls.append(ft.Row(footer_controls, spacing=0, tight=True, vertical_alignment=ft.CrossAxisAlignment.CENTER))
                if reactions:
                    chips = []
                    for name, uids in reactions.items():
                        emoji = REACTION_EMOJIS.get(name)
                        if not emoji:
                            continue
                        mine = current_uid in uids
                        chips.append(ft.Container(
                            content=ft.Text(f"{emoji} {len(uids)}", size=12, color=txt_color),
                            bgcolor=ft.Colors.with_opacity(0.28 if mine else 0.12, txt_color),
                            border_radius=12,
                            padding=ft.Padding.symmetric(horizontal=6, vertical=2),
                            on_click=lambda e, mid=msg_id, r=name, m=data: page.run_task(toggle_reaction, mid, r, m),
                        ))
                    content_controls.append(ft.Row(chips, wrap=True, spacing=4, run_spacing=4))
                bubble = ft.Container(
                    content=ft.Column(content_controls, spacing=2, tight=True, horizontal_alignment=ft.CrossAxisAlignment.START),
                    bgcolor=bg, border=border, border_radius=15, padding=10,
                    max_width=520,
                )
                return ft.Row([bubble], alignment=ft.MainAxisAlignment.END if is_own else ft.MainAxisAlignment.START)

            sidebar_signature = None
            sidebar_lock = asyncio.Lock()

            async def load_chats_sidebar():
                nonlocal sidebar_signature
                async with sidebar_lock:
                    controls = []
                    controls.append(ft.Container(content=ft.Column([ft.Text(current_name, size=20, weight=ft.FontWeight.BOLD, color="#FFFFFF" if page.theme_mode == ft.ThemeMode.DARK else "#2D3748"), ft.Row([ft.IconButton(icon=ft.Icons.SEARCH, on_click=open_search_dialog), ft.IconButton(icon=ft.Icons.LIGHT_MODE if page.theme_mode == ft.ThemeMode.DARK else ft.Icons.DARK_MODE, on_click=lambda e: page.run_task(toggle_theme)), ft.IconButton(icon=ft.Icons.NOTIFICATIONS_ACTIVE if notify_state.get("granted") else ft.Icons.NOTIFICATIONS_NONE, tooltip="Уведомления включены" if notify_state.get("granted") else "Включить уведомления", width=36, height=36, on_click=lambda e: page.run_task(on_notify_button_click, e)), ft.IconButton(icon=ft.Icons.SETTINGS, on_click=open_settings), ft.IconButton(icon=ft.Icons.LOGOUT, on_click=lambda e: page.run_task(logout, e))], alignment=ft.MainAxisAlignment.SPACE_BETWEEN, spacing=0)]), padding=15, bgcolor=ft.Colors.with_opacity(0.05, ft.Colors.WHITE) if page.theme_mode == ft.ThemeMode.DARK else ft.Colors.with_opacity(0.05, ft.Colors.BLACK)))

                    def go_global(e): page.run_task(switch_chat, "global", "Общий чат")
                    _fg = "#FFFFFF" if page.theme_mode == ft.ThemeMode.DARK else "#2D3748"
                    _is_g = (active_chat_id == "global")
                    _gbg = ft.Colors.BLUE_900 if (_is_g and page.theme_mode == ft.ThemeMode.DARK) else ("#5A67D8" if _is_g else None)
                    _gtc = "#FFFFFF" if _is_g else _fg
                    controls.append(ft.ListTile(leading=ft.Icon(ft.Icons.GROUPS, color=_gtc), title=ft.Text("Общий чат", color=_gtc), bgcolor=_gbg, on_click=go_global))
                    controls.append(ft.Divider(height=1))
                    if admin_uid and current_uid == admin_uid:
                        controls.append(ft.ListTile(leading=ft.Icon(ft.Icons.ADMIN_PANEL_SETTINGS, color=_fg), title=ft.Text("Админ-панель", color=_fg), on_click=lambda e: page.run_task(open_requests, e)))

                    peer_entries = []
                    try:
                        # /dms целиком читать нельзя: правила отдают только диалоги, где есть текущий uid.
                        # Поэтому проверяем личные диалоги по списку пользователей (shallow — только наличие).
                        all_users = await (await get_req(f"{DB_URL}/users.json")).json() or {}
                        found_peers = set()
                        for peer_uid, peer in all_users.items():
                            if not peer_uid or peer_uid == current_uid:
                                continue
                            try:
                                _key = dm_chat_key(current_uid, peer_uid)
                                _res = await get_req(f"{DB_URL}/dms/{_key}/messages.json?shallow=true")
                                if _res.status != 200:
                                    continue
                                _msgs = await _res.json()
                            except Exception:
                                continue
                            if not _msgs:
                                continue
                            found_peers.add(peer_uid)
                            peer_name = (peer or {}).get("display_name", "Неизвестный")
                            peer_entries.append((peer_uid, peer_name))
                            def go_dm(e, u=peer_uid, n=peer_name): page.run_task(switch_chat, u, n)
                            is_active = (active_chat_id == peer_uid)
                            bg_col = ft.Colors.BLUE_900 if is_active and page.theme_mode == ft.ThemeMode.DARK else ("#5A67D8" if is_active else None)
                            _dtc = "#FFFFFF" if is_active else ("#FFFFFF" if page.theme_mode == ft.ThemeMode.DARK else "#2D3748")
                            controls.append(ft.ListTile(leading=ft.CircleAvatar(content=ft.Text(peer_name[0].upper() if peer_name else "?", color=_dtc)), title=ft.Text(peer_name, color=_dtc), bgcolor=bg_col, on_click=go_dm))
                        if active_chat_id and active_chat_id != "global" and active_chat_id not in found_peers:
                            controls.append(ft.ListTile(leading=ft.CircleAvatar(content=ft.Text(active_chat_title.value[0].upper() if active_chat_title.value else "?", color="#FFFFFF")), title=ft.Text(active_chat_title.value or "Диалог", color="#FFFFFF"), bgcolor=(ft.Colors.BLUE_900 if page.theme_mode == ft.ThemeMode.DARK else "#5A67D8")))
                    except Exception as ex: log.warning("load_chats_sidebar: %s", ex)
                    signature = (current_name, page.theme_mode, active_chat_id, active_chat_title.value, is_admin_account(), tuple(sorted(peer_entries)), bool(notify_state.get("granted")))
                    if signature != sidebar_signature or not sidebar.controls:
                        sidebar.controls.clear()
                        sidebar.controls.extend(controls)
                        sidebar_signature = signature
                        sidebar.update()

            notify_state["refresh_sidebar"] = load_chats_sidebar

            async def switch_chat(chat_id, title):
                nonlocal active_chat_id, poll_generation, reply_target
                close_sidebar_if_mobile()
                poll_generation += 1
                generation = poll_generation
                active_chat_id = chat_id
                active_chat_title.value = title
                reply_target = None
                reply_text.value = ""
                reply_bar.visible = False
                _reset_pending_image()
                _reset_pending_sticker()
                _reset_pending_file()
                _reset_pending_video()
                try: clear_menu_button.visible = (chat_id != "global")
                except Exception as ex: log.debug("switch_chat: кнопка меню ещё не создана: %s", ex)
                chat_list.controls.clear(); page.update()
                await load_chats_sidebar()
                await load_verified()
                db_path = messages_path(DB_URL, chat_id, current_uid)
                page.run_task(poll_messages, chat_id, db_path, generation)

            notify_state["switch_chat"] = switch_chat

            async def poll_messages(chat_id, db_path, generation=None):
                nonlocal active_chat_id
                polls_count = 0
                last_messages_sig = None
                presence_map = {}
                last_presence_refresh = 0.0
                while active_chat_id == chat_id and not is_maintenance:
                    # новый чат/выход увеличили poll_generation — старый цикл выходит
                    if generation is not None and generation != poll_generation:
                        return
                    try:
                        if await maintenance_kick(): return
                        polls_count += 1
                        if not await check_session():
                            active_chat_id = None; await clear_session(); show_login("Сессия устарела!"); return
                        try: users_map = await (await get_req(f"{DB_URL}/users.json")).json() or {}
                        except Exception: users_map = {}
                        now_mono = time.monotonic()
                        if (not presence_map and now_mono - last_presence_refresh >= 5) or (now_mono - last_presence_refresh >= 10):
                            last_presence_refresh = now_mono
                            try: presence_map = await (await get_req(f"{DB_URL}/presence.json")).json() or {}
                            except Exception as ex: log.debug("poll_messages: presence не обновлён: %s", ex)
                        _now_ms = utc_now_ms()
                        online_map = {
                            uid: is_presence_online(raw, now_ms=_now_ms)
                            for uid, raw in presence_map.items()
                        } if isinstance(presence_map, dict) else {}
                        data = await (await get_req(f"{db_path}.json")).json()
                        valid_msgs = visible_messages_for(parse_messages(data), current_uid)
                        messages_sig = tuple(
                            (
                                m.get('_id'), m.get('uid'), m.get('user'),
                                (users_map.get(m.get('uid')) or {}).get('display_name'),
                                m.get('text'), m.get('timestamp'),
                                normalize_image_data_url(m.get('image')),
                                normalize_sticker_id(m.get('sticker')),
                                normalize_file_payload(m.get('file')),
                                normalize_video_payload(m.get('video')),
                                online_map.get(m.get('uid'), False),
                                tuple(sorted((name, tuple(uids)) for name, uids in normalize_reactions(m.get('reactions')).items())),
                                normalize_reply(m.get('reply_to')),
                            )
                            for m in valid_msgs
                        )
                        if messages_sig != last_messages_sig:
                            last_messages_sig = messages_sig
                            chat_list.controls.clear()
                            if valid_msgs:
                                for msg in valid_msgs:
                                    chat_list.controls.append(create_bubble(msg, users_map, online_map))
                            else:
                                hint = "Начните переписку — это личный диалог" if active_chat_id != "global" else "Сообщений пока нет — напишите первым!"
                                chat_list.controls.append(ft.Container(content=ft.Text(hint, size=14, color="#8B9BB4" if page.theme_mode == ft.ThemeMode.DARK else "#6B7280", text_align=ft.TextAlign.CENTER), alignment=ft.Alignment.CENTER))
                            if chat_list.page: chat_list.update()
                        if polls_count % 5 == 0 and generation == poll_generation:
                            await load_chats_sidebar()
                    except Exception as ex:
                        log.warning("poll_messages(%s): %s", chat_id, ex)
                    await asyncio.sleep(2)

            SEND_COOLDOWN = 1.125  # кулдаун между сообщениями, секунд
            send_next_allowed = 0.0
            send_in_flight = False

            async def do_send(e):
                nonlocal send_next_allowed, send_in_flight, reply_target, pending_image, pending_sticker, pending_file, pending_video
                now = datetime.datetime.now().timestamp()
                if send_in_flight or now < send_next_allowed: return  # кд между сообщениями — не отправляем
                text_value = (new_message.value or "").strip()
                image_to_send = pending_image
                sticker_to_send = pending_sticker
                file_to_send = pending_file
                video_to_send = pending_video
                text_to_send = message_text_for_send(
                    text_value, image_to_send, sticker_to_send, file_to_send, video_to_send,
                )
                if not text_to_send: return
                send_next_allowed = now + SEND_COOLDOWN
                send_in_flight = True
                if await maintenance_kick():
                    send_in_flight = False
                    return
                try:
                    data = {
                        "user": current_name,
                        "uid": current_uid,
                        "email": current_email,
                        "text": text_to_send,
                        "timestamp": utc_now_iso(),
                    }
                    if image_to_send:
                        data["image"] = image_to_send
                    if sticker_to_send:
                        data["sticker"] = sticker_to_send
                    if video_to_send:
                        data["video"] = dict(video_to_send)
                    if file_to_send:
                        data["file"] = dict(file_to_send)
                    if reply_target:
                        data["reply_to"] = dict(reply_target)
                    await post_req(f"{messages_path(DB_URL, active_chat_id, current_uid)}.json", data)
                    new_message.value = ""
                    reply_target = None
                    reply_text.value = ""
                    reply_bar.visible = False
                    if pending_image == image_to_send:
                        _reset_pending_image()
                    if pending_sticker == sticker_to_send:
                        _reset_pending_sticker()
                    if pending_file == file_to_send:
                        _reset_pending_file()
                    if pending_video == video_to_send:
                        _reset_pending_video()
                except Exception:
                    log.exception("Не удалось отправить сообщение")
                    page.snack_bar = ft.SnackBar(ft.Text("Не удалось отправить сообщение. Проверьте интернет."))
                    page.snack_bar.open = True
                send_in_flight = False
                page.update()
            
            send_button.on_click = lambda e: page.run_task(do_send, e)
            new_message.on_submit = lambda e: page.run_task(do_send, e)

            async def toggle_theme():
                page.theme_mode = ft.ThemeMode.LIGHT if page.theme_mode == ft.ThemeMode.DARK else ft.ThemeMode.DARK
                try: sidebar_container.bgcolor = "#1C2541" if page.theme_mode == ft.ThemeMode.DARK else "#F7F8FA"
                except Exception as ex: log.debug("toggle_theme: сайдбар не обновлён: %s", ex)
                page.update(); await load_chats_sidebar(); page.run_task(switch_chat, active_chat_id, active_chat_title.value)

            async def logout(e):
                nonlocal active_chat_id, poll_generation
                poll_generation += 1
                active_chat_id = None
                await stop_presence(True)
                await end_admin_session()
                await clear_session(); show_login()

            async def open_requests(e=None):
                # Админ-панель: заявки, техработы, версия и сообщения общего чата.
                if not (admin_uid and current_uid == admin_uid):
                    return
                if not await ask_admin_key("Введите админ-ключ для доступа к админ-панели."):
                    return
                try:
                    data = await (await get_req(f"{DB_URL}/verify_requests.json")).json() or {}
                except Exception as ex:
                    log.warning("open_requests: заявки не загружены: %s", ex)
                    data = {}
                try:
                    maint = await (await get_req(f"{DB_URL}/settings/maintenance.json")).json()
                except Exception:
                    maint = 0
                try:
                    db_ver = await (await get_req(f"{DB_URL}/settings/version.json")).json() or ""
                except Exception:
                    db_ver = ""
                try:
                    all_msgs = await (await get_req(f"{DB_URL}/messages.json")).json() or {}
                except Exception:
                    all_msgs = {}

                def close_panel():
                    try:
                        admin_dialog.open = False
                        if admin_dialog in page.overlay:
                            page.overlay.remove(admin_dialog)
                        page.update()
                    except Exception:
                        pass

                async def refresh_panel():
                    close_panel()
                    await open_requests(None)

                async def ensure_admin_or_alert():
                    if is_admin_session_active():
                        return True
                    close_panel()
                    return await ask_admin_key("Админ-сессия истекла. Введите ключ снова.")

                rows = [
                    ft.Text("Админ-панель", size=18, weight=ft.FontWeight.BOLD),
                    ft.Text(
                        "Сессия активна до " + datetime.datetime.fromtimestamp(admin_session_until).strftime("%H:%M"),
                        size=12, color="#8B9BB4",
                    ),
                    ft.TextButton("Закрыть админ-режим", on_click=lambda e2: page.run_task(_end_admin_session, e2)),
                    ft.Divider(),
                ]

                async def _end_admin_session(e2):
                    await end_admin_session()
                    close_panel()
                    page.snack_bar = ft.SnackBar(ft.Text("Админ-режим закрыт")); page.snack_bar.open = True; page.update()

                rows.append(ft.Text("Технические работы", size=16, weight=ft.FontWeight.BOLD))
                maint_on = maint in [1, "1"]
                rows.append(ft.Button(
                    "Выключить техработы" if maint_on else "Включить техработы",
                    bgcolor=ft.Colors.ORANGE_400 if maint_on else ft.Colors.BLUE_400,
                    color="white",
                    on_click=lambda e2: page.run_task(_toggle_maintenance, e2),
                ))

                async def _toggle_maintenance(e2):
                    if not await ensure_admin_or_alert():
                        return
                    new_value = 0 if maint_on else 1
                    try:
                        res = await put_req(f"{DB_URL}/settings/maintenance.json", new_value)
                        if res.status not in (200, 204):
                            raise Exception(str(res.status))
                    except Exception:
                        log.exception("Не удалось переключить техработы")
                        page.snack_bar = ft.SnackBar(ft.Text("Не удалось переключить техработы")); page.snack_bar.open = True; page.update()
                        return
                    await refresh_panel()

                rows.append(ft.Divider())
                rows.append(ft.Text("Версия приложения в БД", size=16, weight=ft.FontWeight.BOLD))
                ver_field = ft.TextField(label="Версия", value=str(db_ver or ""))
                rows.append(ver_field)
                rows.append(ft.Button("Сохранить версию", bgcolor=ft.Colors.BLUE_400, color="white", on_click=lambda e2: page.run_task(_save_version, e2)))

                async def _save_version(e2):
                    value = (ver_field.value or "").strip()
                    if not value:
                        page.snack_bar = ft.SnackBar(ft.Text("Введите версию")); page.snack_bar.open = True; page.update()
                        return
                    if not await ensure_admin_or_alert():
                        return
                    try:
                        res = await put_req(f"{DB_URL}/settings/version.json", value)
                        if res.status not in (200, 204):
                            raise Exception(str(res.status))
                    except Exception:
                        log.exception("Не удалось сохранить версию")
                        page.snack_bar = ft.SnackBar(ft.Text("Не удалось сохранить версию")); page.snack_bar.open = True; page.update()
                        return
                    await refresh_panel()

                rows.append(ft.Divider())
                rows.append(ft.Text("Заявки на проверку", size=16, weight=ft.FontWeight.BOLD))
                rows.append(ft.Text("Одобрение открывает вход без галочки. Галочка выдаётся вручную через settings/verified в БД.", size=12, color="#8B9BB4"))
                pending = []
                if isinstance(data, dict):
                    for rid, info in data.items():
                        if isinstance(info, dict) and (info.get("status") or "pending") == "pending":
                            pending.append((str(rid), str(info.get("email") or ""), str(info.get("uid") or rid), str(info.get("requested_at") or "")))
                if not pending:
                    rows.append(ft.Text("Новых заявок нет.", size=14))
                for rid, em, u, ts in pending:
                    async def _approve(e2, r=rid, u2=u, em2=em, ts2=ts):
                        if not await ensure_admin_or_alert():
                            return
                        try:
                            # только фиксируем одобрение заявки; settings/verified не трогаем,
                            # чтобы галочка не выдавалась автоматически
                            await put_req(f"{DB_URL}/verify_requests/{r}.json", {"email": em2, "uid": u2, "status": "approved", "requested_at": ts2})
                        except Exception:
                            log.exception("Не удалось подтвердить заявку %s", r)
                            page.snack_bar = ft.SnackBar(ft.Text("Не удалось подтвердить заявку")); page.snack_bar.open = True; page.update()
                            return
                        await refresh_panel()

                    async def _reject(e2, r=rid, u2=u, em2=em, ts2=ts):
                        if not await ensure_admin_or_alert():
                            return
                        try:
                            await put_req(f"{DB_URL}/verify_requests/{r}.json", {"email": em2, "uid": u2, "status": "rejected", "requested_at": ts2})
                        except Exception:
                            log.exception("Не удалось отклонить заявку %s", r)
                            page.snack_bar = ft.SnackBar(ft.Text("Не удалось отклонить заявку")); page.snack_bar.open = True; page.update()
                            return
                        await refresh_panel()

                    rows.append(ft.Container(content=ft.Column([ft.Text(em, size=14, weight=ft.FontWeight.BOLD), ft.Text(f"uid: {u}", size=12, color="#8B9BB4")], spacing=2), border=ft.Border.all(1, "#3A4A6B" if page.theme_mode == ft.ThemeMode.DARK else "#E2E8F0"), border_radius=8, padding=8))
                    rows.append(ft.Row([ft.Button("Подтвердить", on_click=lambda e2, f=_approve: page.run_task(f, e2), bgcolor=ft.Colors.BLUE_400, color="white"), ft.TextButton("Отклонить", on_click=lambda e2, f=_reject: page.run_task(f, e2))], spacing=10))

                rows.append(ft.Divider())
                rows.append(ft.Text("Последние сообщения общего чата", size=16, weight=ft.FontWeight.BOLD))
                recent = []
                if isinstance(all_msgs, dict):
                    recent = [(str(mid), msg) for mid, msg in all_msgs.items() if isinstance(msg, dict) and "text" in msg]
                    recent.sort(key=lambda item: str(item[1].get("timestamp") or ""), reverse=True)
                    recent = recent[:20]
                if not recent:
                    rows.append(ft.Text("Сообщений нет.", size=14))
                for mid, msg in recent:
                    _text = str(msg.get("text") or "")
                    if len(_text) > 80:
                        _text = _text[:77] + "..."

                    async def _delete_message(e2, m_id=mid):
                        if not await ensure_admin_or_alert():
                            return
                        try:
                            res = await delete_req(f"{DB_URL}/messages/{m_id}.json")
                            if res.status not in (200, 204):
                                raise Exception(str(res.status))
                        except Exception:
                            log.exception("Не удалось удалить сообщение %s", m_id)
                            page.snack_bar = ft.SnackBar(ft.Text("Не удалось удалить сообщение")); page.snack_bar.open = True; page.update()
                            return
                        await refresh_panel()

                    rows.append(ft.Row([
                        ft.Text(f"{msg.get('user', '?')}: {_text}", size=12, expand=True),
                        ft.IconButton(icon=ft.Icons.DELETE_OUTLINE, icon_color=ft.Colors.RED_400, on_click=lambda e2, f=_delete_message: page.run_task(f, e2)),
                    ], spacing=5))

                def close_req(e2):
                    close_panel()

                _admin_w, _admin_h = responsive_dialog_size(page.width, page.height)
                admin_dialog = ft.AlertDialog(
                    title=ft.Text("Админ-панель"),
                    content=ft.Container(
                        content=ft.Column(rows, scroll=ft.ScrollMode.AUTO, tight=True, spacing=8),
                        width=_admin_w,
                        height=_admin_h,
                    ),
                    actions=[ft.TextButton("Закрыть", on_click=close_req)],
                    inset_padding=ft.Padding.symmetric(horizontal=12, vertical=24),
                    content_padding=ft.Padding.symmetric(horizontal=8, vertical=8),
                )
                page.overlay.append(admin_dialog)
                admin_dialog.open = True
                page.update()

            def open_search_dialog(e):
                search_input = ft.TextField(label="Введите никнейм", width=250)
                results_list = ft.Column(spacing=5, scroll=ft.ScrollMode.AUTO, visible=False)
                
                def close_search(e):
                    search_dialog.open = False
                    page.update()
                    
                def start_dm(uid, name):
                    search_dialog.open = False
                    page.update()
                    page.run_task(switch_chat, uid, name)

                async def do_search(e):
                    query = search_input.value.strip().lower(); results_list.controls.clear()
                    if not query: results_list.visible = False; page.update(); return
                    try:
                        all_users = await (await get_req(f"{DB_URL}/users.json")).json()
                        if all_users:
                            for uid, data in all_users.items():
                                if uid != current_uid and query in data.get("display_name", "").lower():
                                    results_list.controls.append(ft.ListTile(title=ft.Text(data.get("display_name", "Неизвестный")), on_click=lambda e, u=uid, n=data.get("display_name"): start_dm(u, n)))
                        if not results_list.controls: results_list.controls.append(ft.Text("Ничего не найдено", text_align=ft.TextAlign.CENTER, width=250))
                        results_list.visible = True
                    except Exception as ex: results_list.controls.append(ft.Text(f"Ошибка: {ex}")); results_list.visible = True
                    page.update()

                search_dialog = ft.AlertDialog(title=ft.Text("Поиск"), content=ft.Container(content=ft.Column([search_input, ft.Row([ft.Button("Найти", on_click=lambda e: page.run_task(do_search, e)), ft.TextButton("Закрыть", on_click=close_search)], alignment=ft.MainAxisAlignment.CENTER), ft.Container(content=results_list, padding=ft.Padding.only(top=10))], tight=True, horizontal_alignment=ft.CrossAxisAlignment.CENTER), width=280), content_padding=ft.Padding.all(15))
                
                page.overlay.append(search_dialog)
                search_dialog.open = True
                page.update()

            def open_settings(e):
                name_field = ft.TextField(label="Новое имя", value=current_name)
                pass_field = ft.TextField(label="Новый пароль", password=True, can_reveal_password=True)
                
                def close_settings(e):
                    settings_dialog.open = False
                    page.update()
                    
                async def save_settings(e):
                    nonlocal current_name
                    try:
                        if name_field.value.strip():
                            # PATCH, чтобы не затереть остальные поля пользователя (email и т.д.)
                            await patch_req(f"{DB_URL}/users/{current_uid}.json", {"display_name": name_field.value.strip()})
                            current_name = name_field.value.strip()
                            session = await load_session()
                            if session: await save_session(session["token"], session["email"], session["uid"], current_name)
                            page.snack_bar = ft.SnackBar(ft.Text("Имя обновлено!")); page.snack_bar.open = True
                        if pass_field.value.strip():
                            res = await post_req(f"https://identitytoolkit.googleapis.com/v1/accounts:update?key={API_KEY}", {"idToken": user_info['idToken'], "password": pass_field.value.strip()})
                            if res.status == 200: page.snack_bar = ft.SnackBar(ft.Text("Пароль обновлен!")); page.snack_bar.open = True
                            else: raise Exception((await res.json()).get("error", {}).get("message", "Ошибка пароля"))
                    except Exception as ex:
                        log.exception("save_settings failed")
                        page.snack_bar = ft.SnackBar(ft.Text(f"Ошибка: {ex}")); page.snack_bar.open = True
                    settings_dialog.open = False
                    page.update()
                    await load_chats_sidebar()

                settings_dialog = ft.AlertDialog(
                    title=ft.Text("Настройки"),
                    content=ft.Column([name_field, pass_field], tight=True, spacing=15),
                    actions=[ft.TextButton("Закрыть", on_click=close_settings), ft.Button("Сохранить", on_click=lambda e: page.run_task(save_settings, e))]
                )
                
                page.overlay.append(settings_dialog)
                settings_dialog.open = True
                page.update()

            async def do_clear_history(e):
                chat_id = active_chat_id
                clear_dialog.open = False
                if not chat_id or chat_id == "global": return
                try:
                    await put_req(f"{messages_path(DB_URL, chat_id, current_uid)}.json", None)
                    chat_list.controls.clear()
                except Exception:
                    log.exception("Не удалось очистить историю")
                    page.snack_bar = ft.SnackBar(ft.Text("Не удалось очистить историю. Проверьте интернет.")); page.snack_bar.open = True
                page.update()

            def open_clear_dialog(e):
                clear_dialog.open = True
                page.update()

            def close_clear_dialog(e):
                clear_dialog.open = False
                page.update()

            clear_dialog = ft.AlertDialog(
                title=ft.Text("Вы точно хотите очистить переписку с этим пользователем?"),
                actions=[ft.Button("Удалить", on_click=do_clear_history, bgcolor=ft.Colors.RED_400, color="white"), ft.TextButton("Отмена", on_click=close_clear_dialog)],
            )
            page.overlay.append(clear_dialog)

            clear_menu_button = ft.PopupMenuButton(icon=ft.Icons.MORE_VERT, visible=False, items=[ft.PopupMenuItem(content=ft.Text("Очистить историю"), on_click=open_clear_dialog)])

            async def show_chat_info(e):
                title = active_chat_title.value or "Чат"
                try: users_map = await (await get_req(f"{DB_URL}/users.json")).json() or {}
                except Exception: users_map = {}
                if active_chat_id == "global":
                    participants = list(users_map.items())
                else:
                    participants = [(current_uid, {"display_name": current_name, "email": current_email}), (active_chat_id, users_map.get(active_chat_id) or {})]
                _tc = "#FFFFFF" if page.theme_mode == ft.ThemeMode.DARK else "#2D3748"
                _sc = "#8B9BB4" if page.theme_mode == ft.ThemeMode.DARK else "#6B7280"
                def user_row(uid, u):
                    name = ((u or {}).get("display_name") or "Неизвестный")
                    _row = [ft.Text(name, size=16, color=_tc)]
                    if uid in verified_uids: _row.append(ft.Image(src=VERIFIED_BADGE_B64, width=14, height=14))
                    if uid == current_uid: _row.append(ft.Text("(вы)", size=13, color=_sc))
                    return ft.ListTile(leading=ft.CircleAvatar(content=ft.Text(name[0].upper() if name else "?", color="#FFFFFF", weight=ft.FontWeight.BOLD), radius=18), title=ft.Row(_row, spacing=6))
                chat_area.content = ft.Column([
                    ft.Container(content=ft.Row([ft.IconButton(icon=ft.Icons.ARROW_BACK, on_click=close_chat_info)]), padding=10),
                    ft.Container(content=ft.Column([ft.CircleAvatar(content=ft.Text(title[0].upper() if title else "?", size=36, weight=ft.FontWeight.BOLD, color="#FFFFFF"), radius=44), ft.Container(height=10), ft.Text(title, size=22, weight=ft.FontWeight.BOLD, color=_tc), ft.Text(f"{len(participants)} участников", size=14, color=_sc)], horizontal_alignment=ft.CrossAxisAlignment.CENTER), alignment=ft.Alignment.CENTER),
                    ft.Container(height=10),
                    ft.ListView(controls=[user_row(u, d) for u, d in participants], expand=True)
                ], expand=True)
                page.update()

            def close_chat_info(e):
                chat_area.content = chat_view
                page.update()

            menu_button = ft.IconButton(icon=ft.Icons.MENU, tooltip="Меню", on_click=toggle_sidebar)
            chat_view = ft.Column([
                ft.Container(content=ft.Row([menu_button, ft.Container(content=active_chat_title, expand=True, on_click=lambda e: page.run_task(show_chat_info, e)), clear_menu_button]), padding=10, bgcolor=ft.Colors.with_opacity(0.05, ft.Colors.WHITE) if page.theme_mode == ft.ThemeMode.DARK else ft.Colors.with_opacity(0.05, ft.Colors.BLACK)),
                chat_list,
                ft.Container(content=ft.Column([reply_bar, image_preview, sticker_preview, file_preview, video_preview, ft.Row([attach_button, attach_file_button, sticker_button, new_message, send_button])], spacing=4, tight=True), padding=10)
            ], expand=True)
            chat_area.content = chat_view

            page.add(ft.Stack([chat_area, scrim, sidebar_container], expand=True))
            page.on_resize = lambda e: apply_layout()
            page.on_connect = lambda e: page.run_task(presence_connect)
            page.on_disconnect = lambda e: page.run_task(presence_disconnect)
            page.on_close = lambda e: page.run_task(presence_disconnect)
            apply_layout(update=False)
            page.update()
            start_presence()
            page.run_task(switch_chat, "global", "Общий чат")
            notify_state["watch_token"] += 1
            page.run_task(notifications_watch, notify_state["session"], notify_state["watch_token"])
        except Exception as ex:
            print(f"CRITICAL ERROR in build_main_layout: {ex}")

    async def init_app():
        nonlocal user_info, current_email, current_uid, current_name
        session = await load_session()
        if session:
            session_invalid = False
            for attempt in range(3):
                try:
                    res = await post_req(f"https://securetoken.googleapis.com/v1/token?key={API_KEY}", {"grant_type": "refresh_token", "refresh_token": session["token"]})
                    if res.status == 200:
                        _tok = await res.json()
                        user_info = {"idToken": _tok["id_token"], "refreshToken": _tok.get("refresh_token", session["token"])}
                        current_email, current_uid, current_name = session["email"], session["uid"], session["name"]
                        await save_session(_tok.get("refresh_token", session["token"]), current_email, current_uid, current_name)
                        await load_admin_uid()
                        if await maintenance_enabled() and not is_admin_account():
                            reset_auth_state()
                            show_maintenance(); return
                        await load_verified()
                        if not (await get_email_verified() or await is_admin_approved() or (admin_uid and current_uid == admin_uid)):
                            show_verify_screen(); return
                        build_main_layout(); return
                    if res.status in (400, 401):
                        session_invalid = True
                        break
                    log.warning("init_app: refresh HTTP %s (попытка %s)", res.status, attempt + 1)
                except Exception as ex:
                    log.warning("init_app: попытка восстановления сессии %s: %s", attempt + 1, ex)
                if attempt < 2:
                    await asyncio.sleep(1)
            reset_auth_state()
            if session_invalid:
                await clear_session()
            else:
                show_login("Не удалось восстановить вход — проверьте интернет и попробуйте снова.")
                return
        if await maintenance_enabled():
            show_maintenance(); return
        show_login()

    page.run_task(init_app)

if __name__ == "__main__":
    ft.run(main)

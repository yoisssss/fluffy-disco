# -*- coding: utf-8 -*-
import warnings
warnings.filterwarnings("ignore", category=FutureWarning)

import flet as ft
import datetime
import asyncio
import requests
import json
import re
import os
import tempfile

API_KEY = "AIzaSyB4Ari33PZQhU0DUFU_yiqzFc5VwGnmbTI"
DB_URL = "https://messenger-8b3b0-default-rtdb.europe-west1.firebasedatabase.app"
CURRENT_VERSION = 1
APP_VERSION = "beta-0.1.4"
UPDATE_URL = "https://github.com/LevMinecraft/fluffy-disco/releases/latest/download/messenger.apk"
# РїСЂРѕРІРµСЂРєР° РїРѕС‡С‚С‹ РїРµСЂРµРґ СЂРµРіРёСЃС‚СЂР°С†РёРµР№: СЃРёРЅС‚Р°РєСЃРёСЃ + РІСЂРµРјРµРЅРЅС‹Рµ РґРѕРјРµРЅС‹ + СЂРµР°Р»СЊРЅС‹Р№ Р»Рё РґРѕРјРµРЅ (MX/A)
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
TEMP_DOMAINS = {"mailinator.com", "10minutemail.com", "10minutemail.net", "tempmail.com", "temp-mail.org", "tempmail.ru", "guerrillamail.com", "guerrillamail.net", "sharklasers.com", "yopmail.com", "yopmail.net", "trashmail.com", "trashmail.ru", "mailnesia.com", "dispostable.com", "getnada.com", "getairmail.com", "fakeinbox.com", "spam4.me", "grr.la", "maildrop.cc", "moakt.com", "1secmail.com", "1secmail.net", "1secmail.org", "tmpmail.net", "tmpmail.org", "tempmailo.com", "emailondeck.com", "mailcatch.com", "tempr.email", "discard.email", "spamgourmet.com", "throwawaymail.com", "mohmal.com", "mytemp.email"}
# РіР°Р»РѕС‡РєР° РІРµСЂРёС„РёРєР°С†РёРё (PNG base64, РїСЂРѕР·СЂР°С‡РЅС‹Р№ С„РѕРЅ); РЅР°СЃС‚СЂРѕР№РєР° РІ Р‘Р”: settings/verified = "uid1,uid2"
VERIFIED_BADGE_B64 = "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"

def main(page: ft.Page):
    page.title = "Aiva"
    page.padding = 0
    page.dark_theme = ft.Theme(color_scheme=ft.ColorScheme(primary="#FFA500", secondary="#FF8C00", surface="#0B132B", on_surface="white"))
    page.theme = ft.Theme(color_scheme=ft.ColorScheme(primary="#5A67D8", secondary="#9F7AEA", surface="#F0F2F5", on_surface="black"))
    page.theme_mode = ft.ThemeMode.DARK

    user_info, current_email, current_uid, current_name, active_chat_id = None, "", "", "", None
    is_maintenance = False
    verified_uids = set()
    admin_uid = ""  # uid Р°РґРјРёРЅРёСЃС‚СЂР°С‚РѕСЂР° вЂ” Р±РµСЂС‘С‚СЃСЏ РёР· Р‘Р”: settings/admin_uid

    def post_req(url, data): return requests.post(url, json=data)
    def get_req(url): return requests.get(url)
    def put_req(url, data): return requests.put(url, json=data)

    async def check_email_real(email):
        # РїСЂРѕРІРµСЂРєР° РїРµСЂРµРґ СЂРµРіРёСЃС‚СЂР°С†РёРµР№: РєРѕСЂСЂРµРєС‚РЅС‹Р№ Р»Рё Р°РґСЂРµСЃ Рё РїСЂРёРЅРёРјР°РµС‚ Р»Рё РґРѕРјРµРЅ РїРёСЃСЊРјР°
        email = (email or "").strip().lower()
        if not EMAIL_RE.match(email):
            raise Exception("Р’РІРµРґРёС‚Рµ РєРѕСЂСЂРµРєС‚РЅС‹Р№ email (РЅР°РїСЂРёРјРµСЂ, name@example.com)")
        domain = email.split("@")[1]
        if domain in TEMP_DOMAINS:
            raise Exception("Р’СЂРµРјРµРЅРЅР°СЏ РїРѕС‡С‚Р° РЅРµ РїРѕРґС…РѕРґРёС‚ вЂ” РёСЃРїРѕР»СЊР·СѓР№С‚Рµ РїРѕСЃС‚РѕСЏРЅРЅС‹Р№ email")
        checked = False
        for host in ("dns.google", "dns.alidns.com"):
            try:
                r = (await asyncio.to_thread(get_req, f"https://{host}/resolve?name={domain}&type=MX")).json()
                if any(a.get("type") == 15 for a in (r.get("Answer") or [])): return
                r = (await asyncio.to_thread(get_req, f"https://{host}/resolve?name={domain}&type=A")).json()
                if any(a.get("type") == 1 for a in (r.get("Answer") or [])): return
                checked = True
            except Exception:
                continue
        if checked:
            raise Exception("РўР°РєР°СЏ РїРѕС‡С‚Р° РЅРµ СЃСѓС‰РµСЃС‚РІСѓРµС‚: РґРѕРјРµРЅ РЅРµ РїСЂРёРЅРёРјР°РµС‚ РїРёСЃСЊРјР°. РџСЂРѕРІРµСЂСЊС‚Рµ Р°РґСЂРµСЃ.")

    async def send_verify_email():
        # РїРёСЃСЊРјРѕ СЃ РїРѕРґС‚РІРµСЂР¶РґРµРЅРёРµРј РїРѕС‡С‚С‹ С‡РµСЂРµР· Firebase
        try:
            res = await asyncio.to_thread(post_req, f"https://identitytoolkit.googleapis.com/v1/accounts:sendOobCode?key={API_KEY}", {"requestType": "VERIFY_EMAIL", "idToken": user_info["idToken"]})
        except Exception:
            return False, "РќРµ СѓРґР°Р»РѕСЃСЊ РѕС‚РїСЂР°РІРёС‚СЊ РїРёСЃСЊРјРѕ вЂ” РїСЂРѕРІРµСЂСЊС‚Рµ РёРЅС‚РµСЂРЅРµС‚ Рё РїРѕРїСЂРѕР±СѓР№С‚Рµ СЃРЅРѕРІР°."
        if res.status_code != 200:
            _em = ""
            try:
                _em = str((res.json().get("error") or {}).get("message", "") or "")
            except Exception:
                _em = ""
            if "EMAIL_NOT_FOUND" in _em:
                return False, "РђРєРєР°СѓРЅС‚ СЃ С‚Р°РєРѕР№ РїРѕС‡С‚РѕР№ РЅРµ РЅР°Р№РґРµРЅ. Р—Р°СЂРµРіРёСЃС‚СЂРёСЂСѓР№С‚РµСЃСЊ Р·Р°РЅРѕРІРѕ."
            if "TOO_MANY_ATTEMPTS" in _em:
                return False, "РЎР»РёС€РєРѕРј РјРЅРѕРіРѕ РїРѕРїС‹С‚РѕРє РѕС‚РїСЂР°РІРєРё. РџРѕРґРѕР¶РґРёС‚Рµ РїР°СЂСѓ РјРёРЅСѓС‚ Рё РїРѕРїСЂРѕР±СѓР№С‚Рµ СЃРЅРѕРІР°."
            return False, "РќРµ СѓРґР°Р»РѕСЃСЊ РѕС‚РїСЂР°РІРёС‚СЊ РїРёСЃСЊРјРѕ СЃ РїРѕРґС‚РІРµСЂР¶РґРµРЅРёРµРј. РќР°Р¶РјРёС‚Рµ В«РћС‚РїСЂР°РІРёС‚СЊ РїРёСЃСЊРјРѕ Р·Р°РЅРѕРІРѕВ»."
        return True, ""

    async def get_email_verified():
        # РїСЂРѕРІРµСЂСЏРµС‚, РїРѕРґС‚РІРµСЂРґРёР» Р»Рё РїРѕР»СЊР·РѕРІР°С‚РµР»СЊ РїРѕС‡С‚Сѓ (accounts:lookup)
        try:
            res = await asyncio.to_thread(post_req, f"https://identitytoolkit.googleapis.com/v1/accounts:lookup?key={API_KEY}", {"idToken": user_info["idToken"]})
            if res.status_code == 200:
                users = res.json().get("users") or []
                return bool(users and users[0].get("emailVerified"))
            if res.status_code == 400 and user_info.get("refreshToken"):
                r = await asyncio.to_thread(post_req, f"https://securetoken.googleapis.com/v1/token?key={API_KEY}", {"grant_type": "refresh_token", "refresh_token": user_info["refreshToken"]})
                if r.status_code == 200:
                    _nd = r.json()
                    user_info["idToken"] = _nd["id_token"]
                    if _nd.get("refresh_token"): user_info["refreshToken"] = _nd["refresh_token"]
                    res2 = await asyncio.to_thread(post_req, f"https://identitytoolkit.googleapis.com/v1/accounts:lookup?key={API_KEY}", {"idToken": user_info["idToken"]})
                    if res2.status_code == 200:
                        users2 = res2.json().get("users") or []
                        return bool(users2 and users2[0].get("emailVerified"))
            return False
        except Exception:
            raise Exception("РќРµ СѓРґР°Р»РѕСЃСЊ РїСЂРѕРІРµСЂРёС‚СЊ РїРѕРґС‚РІРµСЂР¶РґРµРЅРёРµ вЂ” РїСЂРѕРІРµСЂСЊС‚Рµ РёРЅС‚РµСЂРЅРµС‚ Рё РїРѕРїСЂРѕР±СѓР№С‚Рµ СЃРЅРѕРІР°")

    def show_verify_screen(notice=None):
        page.clean(); page.padding = 10
        _tc = "#FFFFFF" if page.theme_mode == ft.ThemeMode.DARK else "#2D3748"
        _sc = "#8B9BB4" if page.theme_mode == ft.ThemeMode.DARK else "#6B7280"
        notice_text = ft.Text(notice if notice else f"РњС‹ РѕС‚РїСЂР°РІРёР»Рё РїРёСЃСЊРјРѕ СЃ РїРѕРґС‚РІРµСЂР¶РґРµРЅРёРµРј РЅР° {current_email}.\nРћС‚РєСЂРѕР№С‚Рµ РµРіРѕ Рё РЅР°Р¶РјРёС‚Рµ РєРЅРѕРїРєСѓ РїРѕРґС‚РІРµСЂР¶РґРµРЅРёСЏ, Р·Р°С‚РµРј РЅР°Р¶РјРёС‚Рµ В«РЇ РїРѕРґС‚РІРµСЂРґРёР»В».\n\nР•СЃР»Рё РїРёСЃСЊРјР° РЅРµС‚ вЂ” РїСЂРѕРІРµСЂСЊС‚Рµ РїР°РїРєРё В«РЎРїР°РјВ» Рё В«Р Р°СЃСЃС‹Р»РєРёВ», РѕРЅРѕ РјРѕР¶РµС‚ РґРѕР№С‚Рё СЃ Р·Р°РґРµСЂР¶РєРѕР№ РґРѕ РїР°СЂС‹ РјРёРЅСѓС‚.", size=15, color=_sc, text_align=ft.TextAlign.CENTER)
        btn_check = ft.Button("РЇ РїРѕРґС‚РІРµСЂРґРёР»", width=220, height=45, bgcolor=ft.Colors.BLUE_400, color="white")
        btn_resend = ft.TextButton("РћС‚РїСЂР°РІРёС‚СЊ РїРёСЃСЊРјРѕ Р·Р°РЅРѕРІРѕ")
        btn_exit = ft.TextButton("Р’С‹Р№С‚Рё")
        btn_request = ft.TextButton("РћСЃС‚Р°РІРёС‚СЊ Р·Р°СЏРІРєСѓ РЅР° РїСЂРѕРІРµСЂРєСѓ")

        async def verify_check(e):
            try:
                _ev = await get_email_verified()
            except Exception as ex:
                notice_text.value = str(ex)
                page.update()
                return
            if _ev or await is_admin_approved() or (admin_uid and current_uid == admin_uid):
                build_main_layout()
                return
            notice_text.value = "РџРѕС‡С‚Р° РµС‰С‘ РЅРµ РїРѕРґС‚РІРµСЂР¶РґРµРЅР°. Р•СЃР»Рё РїРёСЃСЊРјРѕ РЅРµ РїСЂРёС…РѕРґРёС‚ вЂ” РЅР°Р¶РјРёС‚Рµ В«РћСЃС‚Р°РІРёС‚СЊ Р·Р°СЏРІРєСѓ РЅР° РїСЂРѕРІРµСЂРєСѓВ», Р°РґРјРёРЅРёСЃС‚СЂР°С‚РѕСЂ РїРѕРґС‚РІРµСЂРґРёС‚ РІСЂСѓС‡РЅСѓСЋ."
            page.update()

        async def resend_verify(e):
            ok, _verr = await send_verify_email()
            notice_text.value = "РџРёСЃСЊРјРѕ РѕС‚РїСЂР°РІР»РµРЅРѕ Р·Р°РЅРѕРІРѕ вЂ” РїСЂРѕРІРµСЂСЊС‚Рµ РїРѕС‡С‚Сѓ (Рё РїР°РїРєРё В«РЎРїР°РјВ»/В«Р Р°СЃСЃС‹Р»РєРёВ»)." if ok else (_verr or "РќРµ СѓРґР°Р»РѕСЃСЊ РѕС‚РїСЂР°РІРёС‚СЊ РїРёСЃСЊРјРѕ. РџРѕРїСЂРѕР±СѓР№С‚Рµ РїРѕР·Р¶Рµ.")
            page.update()

        async def submit_verify_request(e):
            try:
                await asyncio.to_thread(put_req, f"{DB_URL}/verify_requests/{current_uid}.json", {"email": current_email, "uid": current_uid, "name": current_name, "requested_at": datetime.datetime.now().isoformat(), "status": "pending"})
                try:
                    _au = (await asyncio.to_thread(get_req, f"{DB_URL}/settings/admin_uid.json")).json()
                    _admin = str(_au or "")
                except Exception:
                    _admin = ""
                if _admin and _admin != current_uid:
                    try:
                        _dm = f"{DB_URL}/dms/{'_'.join(sorted([current_uid, _admin]))}/messages.json"
                        await asyncio.to_thread(post_req, _dm, {"user": current_name, "uid": current_uid, "email": current_email, "text": f"Р—Р°СЏРІРєР° РЅР° РїРѕРґС‚РІРµСЂР¶РґРµРЅРёРµ РїРѕС‡С‚С‹: {current_email} (uid: {current_uid})", "timestamp": datetime.datetime.now().isoformat()})
                    except Exception: pass
                notice_text.value = "Р—Р°СЏРІРєР° РѕС‚РїСЂР°РІР»РµРЅР° Р°РґРјРёРЅРёСЃС‚СЂР°С‚РѕСЂСѓ вЂ” РїРѕС‡С‚Р° Рё uid РїРµСЂРµРґР°РЅС‹. РџРѕСЃР»Рµ СЂСѓС‡РЅРѕРіРѕ РїРѕРґС‚РІРµСЂР¶РґРµРЅРёСЏ РІРѕР№РґРёС‚Рµ РїРѕ РєРЅРѕРїРєРµ В«РЇ РїРѕРґС‚РІРµСЂРґРёР»В» РёР»Рё РїРµСЂРµР·Р°РїСѓСЃС‚РёС‚Рµ РїСЂРёР»РѕР¶РµРЅРёРµ."
            except Exception:
                notice_text.value = "РќРµ СѓРґР°Р»РѕСЃСЊ РѕС‚РїСЂР°РІРёС‚СЊ Р·Р°СЏРІРєСѓ вЂ” РїСЂРѕРІРµСЂСЊС‚Рµ РёРЅС‚РµСЂРЅРµС‚ Рё РїРѕРїСЂРѕР±СѓР№С‚Рµ СЃРЅРѕРІР°."
            page.update()

        async def verify_logout(e):
            nonlocal active_chat_id
            active_chat_id = None
            await clear_session()
            show_login()

        btn_check.on_click = lambda e: page.run_task(verify_check, e)
        btn_resend.on_click = lambda e: page.run_task(resend_verify, e)
        btn_request.on_click = lambda e: page.run_task(submit_verify_request, e)
        btn_exit.on_click = lambda e: page.run_task(verify_logout, e)

        page.add(ft.SafeArea(ft.Container(content=ft.Column([ft.Text("РџРѕРґС‚РІРµСЂР¶РґРµРЅРёРµ РїРѕС‡С‚С‹", size=24, weight=ft.FontWeight.BOLD, color=_tc), ft.Container(height=10), notice_text, ft.Container(height=15), btn_check, ft.Container(height=5), btn_resend, btn_request, btn_exit], horizontal_alignment=ft.CrossAxisAlignment.CENTER, alignment=ft.MainAxisAlignment.CENTER), alignment=ft.Alignment.CENTER, expand=True), expand=True))
        page.update()

    session_store = None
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

    async def save_session(token, email, uid, name):
        try:
            if session_store is not None:
                await session_store.set("flet_messenger_session", json.dumps({"token": token, "email": email, "uid": uid, "name": name}))
        except Exception: pass

    async def load_session():
        try:
            if session_store is not None:
                data = await session_store.get("flet_messenger_session")
                if data: return json.loads(data)
        except Exception: pass
        return None

    async def clear_session():
        try:
            if session_store is not None:
                await session_store.remove("flet_messenger_session")
        except Exception: pass

    def show_maintenance():
        nonlocal active_chat_id, is_maintenance
        is_maintenance = True; active_chat_id = None
        page.clean(); page.padding = 10
        page.add(ft.SafeArea(ft.Container(content=ft.Column([ft.Text("рџ› пёЏ", size=80), ft.Text("РўРµС…РЅРёС‡РµСЃРєРёРµ СЂР°Р±РѕС‚С‹.", size=28, weight=ft.FontWeight.BOLD), ft.Text("РЎРєРѕСЂРѕ РІСЃРµ РїРѕС‡РёРЅРёРј!", size=20)], alignment=ft.MainAxisAlignment.CENTER, horizontal_alignment=ft.CrossAxisAlignment.CENTER), alignment=ft.Alignment.CENTER, expand=True), expand=True))
        page.update()

    async def maintenance_kick():
        nonlocal is_maintenance
        try:
            flag = (await asyncio.to_thread(get_req, f"{DB_URL}/settings/maintenance.json")).json()
        except Exception:
            return False
        if flag in [1, "1"]:
            is_maintenance = True; active_chat_id = None
            show_maintenance()
            return True
        return False

    def version_tuple(v):
        try:
            _s = str(v).strip().lower()
            _nums = tuple(int(x) for x in re.findall(r'\d+', _s))
            _lets = tuple(ord(c) for c in re.findall(r'[a-z]', _s))
            return (_nums, _lets)
        except Exception:
            return ((0,), ())

    update_prompted = False

    def show_update_dialog(db_ver):
        def later(e):
            update_dialog.open = False
            page.update()
        def start_download(e):
            update_dialog.open = False
            page.update()
            page.run_task(ft.UrlLauncher().launch_url, UPDATE_URL)
        update_dialog = ft.AlertDialog(
            title=ft.Text("Р”РѕСЃС‚СѓРїРЅРѕ РѕР±РЅРѕРІР»РµРЅРёРµ"),
            content=ft.Text(f"Р’РµСЂСЃРёСЏ РІ Р±Р°Р·Рµ: {db_ver}, Сѓ РІР°СЃ: {APP_VERSION}. РЈСЃС‚Р°РЅРѕРІРёС‚СЊ РЅРѕРІСѓСЋ РІРµСЂСЃРёСЋ РїСЂРёР»РѕР¶РµРЅРёСЏ?"),
            actions=[ft.Button("РЈСЃС‚Р°РЅРѕРІРёС‚СЊ", on_click=start_download, bgcolor=ft.Colors.BLUE_400, color="white"), ft.TextButton("РџРѕР·Р¶Рµ", on_click=later)],
        )
        page.overlay.append(update_dialog)
        update_dialog.open = True
        page.update()

    async def download_update():
        dl_cancel = {"v": False}
        dl_pb = ft.ProgressBar(width=240)
        dl_pct = ft.Text("РџРѕРґРіРѕС‚РѕРІРєР°вЂ¦", size=13)
        def _cancel_dl(e):
            dl_cancel["v"] = True
            dl_dialog.open = False
            page.update()
        dl_dialog = ft.AlertDialog(
            title=ft.Text("Р—Р°РіСЂСѓР·РєР° РѕР±РЅРѕРІР»РµРЅРёСЏ"),
            content=ft.Column([ft.Text("РЎРєР°С‡РёРІР°РЅРёРµ РЅРѕРІРѕР№ РІРµСЂСЃРёРёвЂ¦", size=14), dl_pb, dl_pct], tight=True),
            actions=[ft.TextButton("РћС‚РјРµРЅР°", on_click=_cancel_dl)],
        )
        page.overlay.append(dl_dialog)
        dl_dialog.open = True
        page.update()
        try:
            resp = await asyncio.to_thread(requests.get, UPDATE_URL, stream=True, timeout=60)
        except Exception:
            resp = None
        try:
            if resp is not None and resp.status_code == 200:
                try:
                    _dl_dir = tempfile.gettempdir()
                except Exception:
                    _dl_dir = ""
                if not _dl_dir or not os.path.isdir(_dl_dir):
                    _dl_dir = os.getcwd()
                _dl_path = os.path.join(_dl_dir, "aiva_update.apk")
                total = int(resp.headers.get("content-length") or 0)
                _it = resp.iter_content(262144)
                written = 0
                with open(_dl_path, "wb") as f:
                    while not dl_cancel["v"]:
                        chunk = await asyncio.to_thread(next, _it, None)
                        if chunk is None:
                            break
                        f.write(chunk)
                        written += len(chunk)
                        if total:
                            dl_pb.value = min(1.0, written / total)
                        dl_pct.value = (f"{int(written * 100 / total)}%" if total else f"{written // 1024} РљР‘")
                        page.update()
                if dl_cancel["v"]:
                    return
                dl_dialog.open = False
                page.update()

                def _try_open():
                    for _u in (_dl_path, "file://" + _dl_path):
                        try:
                            page.launch_url(_u)
                            return True
                        except Exception:
                            pass
                    return False
                def _open_e(e):
                    done_dlg.open = False
                    page.update()
                    if not _try_open():
                        try: page.run_task(ft.UrlLauncher().launch_url, UPDATE_URL)
                        except Exception: pass
                def _close_e(e):
                    done_dlg.open = False
                    page.update()
                done_dlg = ft.AlertDialog(
                    title=ft.Text("РћР±РЅРѕРІР»РµРЅРёРµ Р·Р°РіСЂСѓР¶РµРЅРѕ"),
                    content=ft.Text(f"Р¤Р°Р№Р» СЃРѕС…СЂР°РЅС‘РЅ: {_dl_path}. РќР°Р¶РјРёС‚Рµ В«РћС‚РєСЂС‹С‚СЊ APKВ», С‡С‚РѕР±С‹ СѓСЃС‚Р°РЅРѕРІРёС‚СЊ РµРіРѕ."),
                    actions=[ft.Button("РћС‚РєСЂС‹С‚СЊ APK", on_click=_open_e, bgcolor=ft.Colors.BLUE_400, color="white"), ft.TextButton("Р—Р°РєСЂС‹С‚СЊ", on_click=_close_e)],
                )
                page.overlay.append(done_dlg)
                done_dlg.open = True
                page.update()
                _try_open()
            else:
                dl_dialog.open = False
                page.snack_bar = ft.SnackBar(ft.Text("РќРµ СѓРґР°Р»РѕСЃСЊ СЃРєР°С‡Р°С‚СЊ РѕР±РЅРѕРІР»РµРЅРёРµ. РџСЂРѕРІРµСЂСЊС‚Рµ РёРЅС‚РµСЂРЅРµС‚ Рё РїРѕРїСЂРѕР±СѓР№С‚Рµ РїРѕР·Р¶Рµ."))
                page.snack_bar.open = True
                page.update()
        except Exception:
            try:
                dl_dialog.open = False
                page.update()
            except Exception:
                pass

    async def check_update():
        nonlocal update_prompted
        try:
            db_ver = (await asyncio.to_thread(get_req, f"{DB_URL}/settings/version.json")).json()
        except Exception:
            return
        if not db_ver or update_prompted:
            return
        try:
            if version_tuple(db_ver) > version_tuple(APP_VERSION):
                update_prompted = True
                show_update_dialog(str(db_ver))
        except Exception:
            pass

    async def load_verified():
        try:
            raw = (await asyncio.to_thread(get_req, f"{DB_URL}/settings/verified.json")).json()
        except Exception:
            return
        _new = set()
        try:
            if isinstance(raw, str): _new = {u.strip() for u in raw.split(",") if u.strip()}
            elif isinstance(raw, dict): _new = {str(u) for u in raw.keys()}
            elif isinstance(raw, list): _new = {str(u) for u in raw}
        except Exception: pass
        verified_uids.clear(); verified_uids.update(_new)

    def show_login(error_msg=None):
        nonlocal is_maintenance
        is_maintenance = False
        page.clean(); page.padding = 10
        
        email_input = ft.TextField(label="Email")
        pass_input = ft.TextField(label="РџР°СЂРѕР»СЊ", password=True, can_reveal_password=True)
        loading_ring = ft.ProgressRing(visible=False, width=40, height=40)
        btn_login = ft.Button("Р’РѕР№С‚Рё", width=140, height=45)
        btn_register = ft.Button("Р РµРіРёСЃС‚СЂР°С†РёСЏ", width=140, height=45)
        error_banner = ft.Container(content=ft.Text(error_msg if error_msg else "", color=ft.Colors.WHITE, size=14), bgcolor=ft.Colors.RED_400, padding=10, border_radius=8, visible=bool(error_msg))

        def show_error(msg):
            error_banner.content.value = msg; error_banner.visible = True; page.update()

        async def do_login(e):
            nonlocal user_info, current_email, current_uid, current_name, admin_uid
            if await maintenance_kick(): return
            try:
                res = await asyncio.to_thread(post_req, f"https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key={API_KEY}", {"email": email_input.value, "password": pass_input.value, "returnSecureToken": True})
                if res.status_code != 200:
                    code = res.json().get("error", {}).get("message", "")
                    if code == "USER_DISABLED": raise Exception("РђРєРєР°СѓРЅС‚ Р·Р°Р±Р»РѕРєРёСЂРѕРІР°РЅ!")
                    elif code in ["INVALID_PASSWORD", "EMAIL_NOT_FOUND"]: raise Exception("РќРµРІРµСЂРЅС‹Р№ email РёР»Рё РїР°СЂРѕР»СЊ")
                    else: raise Exception(f"РћС€РёР±РєР°: {code}")
                
                data = res.json()
                user_info, current_email, current_uid = data, data['email'], data['localId']
                u_data = (await asyncio.to_thread(get_req, f"{DB_URL}/users/{current_uid}.json")).json()
                current_name = u_data["display_name"] if u_data and "display_name" in u_data else current_email.split("@")[0]
                await save_session(data['refreshToken'], current_email, current_uid, current_name)
                await load_admin_uid()
                if not (await get_email_verified() or await is_admin_approved() or (admin_uid and current_uid == admin_uid)):
                    show_verify_screen()
                    return
                build_main_layout()
            except Exception as ex: show_error(str(ex))
            finally:
                try:
                    if loading_ring.page is not None:
                        loading_ring.visible = False; btn_login.disabled = False; btn_register.disabled = False; email_input.disabled = False; pass_input.disabled = False; page.update()
                except RuntimeError: pass

        async def do_register(e):
            nonlocal user_info, current_email, current_uid, current_name
            if await maintenance_kick(): return
            try:
                await check_email_real(email_input.value)
                res = await asyncio.to_thread(post_req, f"https://identitytoolkit.googleapis.com/v1/accounts:signUp?key={API_KEY}", {"email": email_input.value, "password": pass_input.value, "returnSecureToken": True})
                if res.status_code != 200: raise Exception(res.json().get("error", {}).get("message", "РћС€РёР±РєР° СЂРµРіРёСЃС‚СЂР°С†РёРё"))
                data = res.json()
                user_info, current_email, current_uid = data, data['email'], data['localId']
                current_name = current_email.split("@")[0]
                await save_session(data['refreshToken'], current_email, current_uid, current_name)
                await asyncio.to_thread(put_req, f"{DB_URL}/users/{current_uid}.json", {"display_name": current_name, "email": current_email})
                await load_admin_uid()
                _vok, _verr = await send_verify_email()
                show_verify_screen(_verr if not _vok else None)
            except Exception as ex: show_error(str(ex))
            finally:
                try:
                    if loading_ring.page is not None:
                        loading_ring.visible = False; btn_login.disabled = False; btn_register.disabled = False; email_input.disabled = False; pass_input.disabled = False; page.update()
                except RuntimeError: pass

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

        page.add(ft.SafeArea(ft.Container(content=ft.Column([ft.Text("Р’С…РѕРґ РІ Aiva", size=28, weight=ft.FontWeight.BOLD), ft.Container(height=20), email_input, pass_input, error_banner, ft.Container(height=10), ft.Row([btn_login, btn_register], alignment=ft.MainAxisAlignment.CENTER, spacing=10), ft.Container(height=20), loading_ring], alignment=ft.MainAxisAlignment.CENTER, horizontal_alignment=ft.CrossAxisAlignment.CENTER), alignment=ft.Alignment.CENTER, expand=True), expand=True))
        page.update()

    async def check_session():
        if is_maintenance: return False
        if not user_info or "idToken" not in user_info: return False
        try:
            res = await asyncio.to_thread(post_req, f"https://identitytoolkit.googleapis.com/v1/accounts:lookup?key={API_KEY}", {"idToken": user_info["idToken"]})
            if res.status_code == 200:
                data = res.json()
                users = data.get("users") or []
                if not users: return False
                return not users[0].get("disabled", False)
            if res.status_code == 400 and user_info.get("refreshToken"):
                r = await asyncio.to_thread(post_req, f"https://securetoken.googleapis.com/v1/token?key={API_KEY}", {"grant_type": "refresh_token", "refresh_token": user_info["refreshToken"]})
                if r.status_code == 200:
                    _nd = r.json()
                    user_info["idToken"] = _nd["id_token"]
                    if _nd.get("refresh_token"):
                        user_info["refreshToken"] = _nd["refresh_token"]
                        _s = await load_session()
                        if _s: await save_session(_nd["refresh_token"], _s["email"], _s["uid"], _s["name"])
                    return True
            return False
        except Exception:
            return True

    async def is_admin_approved():
        # РїРѕРґС‚РІРµСЂР¶РґРµРЅРёРµ РїРѕС‡С‚С‹ С‡РµСЂРµР· Р‘Р”: uid РµСЃС‚СЊ РІ settings/verified вЂ” РїРёСЃСЊРјРѕ РЅРµ С‚СЂРµР±СѓРµС‚СЃСЏ
        try:
            raw = (await asyncio.to_thread(get_req, f"{DB_URL}/settings/verified.json")).json()
        except Exception:
            return False
        _uids = set()
        try:
            if isinstance(raw, str): _uids = {u.strip() for u in raw.split(",") if u.strip()}
            elif isinstance(raw, dict): _uids = {str(u) for u in raw.keys()}
            elif isinstance(raw, list): _uids = {str(u) for u in raw}
        except Exception: pass
        return current_uid in _uids

    async def load_admin_uid():
        nonlocal admin_uid
        try:
            _au = (await asyncio.to_thread(get_req, f"{DB_URL}/settings/admin_uid.json")).json()
            admin_uid = str(_au or "")
        except Exception:
            admin_uid = ""

    def build_main_layout():
        try:
            page.clean(); page.padding = 0
            
            sidebar = ft.Column(spacing=0)
            sidebar_container = ft.Container(content=sidebar, width=0, bgcolor="#1C2541" if page.theme_mode == ft.ThemeMode.DARK else "#F7F8FA", clip_behavior=ft.ClipBehavior.HARD_EDGE)
            
            def toggle_sidebar(e):
                sidebar_container.width = 260 if sidebar_container.width == 0 else 0
                page.update()

            chat_area = ft.Container(expand=True)
            active_chat_title = ft.Text("РћР±С‰РёР№ С‡Р°С‚", size=18, weight=ft.FontWeight.BOLD, expand=True)
            chat_list = ft.ListView(expand=True, spacing=10, auto_scroll=True)
            new_message = ft.TextField(hint_text="РЎРѕРѕР±С‰РµРЅРёРµ...", expand=True, border_radius=20)
            send_button = ft.IconButton(icon=ft.Icons.SEND, icon_color=ft.Colors.BLUE)

            def create_bubble(data, users_map=None):
                _u = (users_map or {}).get(data.get('uid'), {}) if data.get('uid') else {}
                nick = (_u or {}).get('display_name') or data.get('user', 'Р“РѕСЃС‚СЊ')
                is_own = (data.get('email') == current_email)
                try: time_str = datetime.datetime.fromisoformat(data.get('timestamp', '')).strftime("%H:%M")
                except: time_str = ""
                bg, txt_color, border = ("#FFA500", "black", None) if is_own else ("#1C2541", "white", ft.Border.all(1, "#FFA500")) if page.theme_mode == ft.ThemeMode.DARK else ("#5A67D8", "white", None) if is_own else ("white", "black", ft.Border.all(1, "#9F7AEA"))
                nick_controls = [ft.Text(nick, size=12, color=txt_color)]
                if data.get('uid') in verified_uids: nick_controls.append(ft.Image(src=VERIFIED_BADGE_B64, width=14, height=14))
                nick_wrap = ft.Row(nick_controls, spacing=3, tight=True)
                bubble = ft.Container(
                    content=ft.Column([
                        nick_wrap,
                        ft.Text(data.get('text', ''), size=16, color=txt_color),
                        ft.Text(time_str, size=10, color=txt_color),
                    ], spacing=2, tight=True, horizontal_alignment=ft.CrossAxisAlignment.START),
                    bgcolor=bg, border=border, border_radius=15, padding=10,
                )
                return ft.Row([bubble], alignment=ft.MainAxisAlignment.END if is_own else ft.MainAxisAlignment.START)

            async def load_chats_sidebar():
                sidebar.controls.clear()
                sidebar.controls.append(ft.Container(content=ft.Column([ft.Text(current_name, size=20, weight=ft.FontWeight.BOLD, color="#FFFFFF" if page.theme_mode == ft.ThemeMode.DARK else "#2D3748"), ft.Row([ft.IconButton(icon=ft.Icons.SEARCH, on_click=open_search_dialog), ft.IconButton(icon=ft.Icons.LIGHT_MODE, on_click=lambda e: page.run_task(toggle_theme)), ft.IconButton(icon=ft.Icons.SETTINGS, on_click=open_settings), ft.IconButton(icon=ft.Icons.LOGOUT, on_click=lambda e: page.run_task(logout, e))])]), padding=15))
                
                def go_global(e): sidebar_container.width = 0; page.update(); page.run_task(switch_chat, "global", "РћР±С‰РёР№ С‡Р°С‚")
                _fg = "#FFFFFF" if page.theme_mode == ft.ThemeMode.DARK else "#2D3748"
                _is_g = (active_chat_id == "global")
                _gbg = ft.Colors.BLUE_900 if (_is_g and page.theme_mode == ft.ThemeMode.DARK) else ("#5A67D8" if _is_g else None)
                _gtc = "#FFFFFF" if _is_g else _fg
                sidebar.controls.append(ft.ListTile(leading=ft.Icon(ft.Icons.GROUPS, color=_gtc), title=ft.Text("РћР±С‰РёР№ С‡Р°С‚", color=_gtc), bgcolor=_gbg, on_click=go_global))
                sidebar.controls.append(ft.Divider(height=1))
                if admin_uid and current_uid == admin_uid:
                    sidebar.controls.append(ft.ListTile(leading=ft.Icon(ft.Icons.VERIFIED, color=_fg), title=ft.Text("Р—Р°СЏРІРєРё РЅР° РїСЂРѕРІРµСЂРєСѓ", color=_fg), on_click=lambda e: page.run_task(open_requests, e)))

                try:
                    dms_data = (await asyncio.to_thread(get_req, f"{DB_URL}/dms.json")).json()
                    all_users = (await asyncio.to_thread(get_req, f"{DB_URL}/users.json")).json() or {}
                    if dms_data:
                        for dm_key in dms_data.keys():
                            if current_uid in dm_key:
                                other_uid = dm_key.replace(current_uid, "").replace("_", "")
                                if other_uid:
                                    other_name = all_users.get(other_uid, {}).get("display_name", "РќРµРёР·РІРµСЃС‚РЅС‹Р№")
                                    def go_dm(e, u=other_uid, n=other_name): sidebar_container.width = 0; page.update(); page.run_task(switch_chat, u, n)
                                    _dtc = "#FFFFFF" if active_chat_id == other_uid else ("#FFFFFF" if page.theme_mode == ft.ThemeMode.DARK else "#2D3748")
                                    sidebar.controls.append(ft.ListTile(leading=ft.Icon(ft.Icons.PERSON, color=_dtc), title=ft.Text(other_name, color=_dtc), bgcolor=(ft.Colors.BLUE_900 if active_chat_id == other_uid and page.theme_mode == ft.ThemeMode.DARK else ("#5A67D8" if active_chat_id == other_uid else None)), on_click=go_dm))
                    if active_chat_id and active_chat_id != "global" and (not dms_data or not any(current_uid in k and active_chat_id in k for k in (dms_data or {}).keys())):
                        sidebar.controls.append(ft.ListTile(leading=ft.Icon(ft.Icons.PERSON, color="#FFFFFF"), title=ft.Text(active_chat_title.value or "Р”РёР°Р»РѕРі", color="#FFFFFF"), bgcolor=(ft.Colors.BLUE_900 if page.theme_mode == ft.ThemeMode.DARK else "#5A67D8")))
                except: pass
                sidebar.update()

            async def switch_chat(chat_id, title):
                nonlocal active_chat_id
                active_chat_id = chat_id
                active_chat_title.value = title
                try: clear_menu_button.visible = (chat_id != "global")
                except Exception: pass
                chat_list.controls.clear(); page.update()
                await load_chats_sidebar()
                await load_verified()
                db_path = f"{DB_URL}/messages" if chat_id == "global" else f"{DB_URL}/dms/{'_'.join(sorted([current_uid, chat_id]))}/messages"
                page.run_task(poll_messages, chat_id, db_path)

            async def poll_messages(chat_id, db_path):
                nonlocal active_chat_id
                polls_count = 0
                while active_chat_id == chat_id and not is_maintenance:
                    try:
                        if await maintenance_kick(): return
                        polls_count += 1
                        if polls_count % 15 == 0: await check_update(); await load_verified()
                        if not await check_session():
                            active_chat_id = None; show_login("РЎРµСЃСЃРёСЏ СѓСЃС‚Р°СЂРµР»Р°! Р’РѕР№РґРёС‚Рµ Р·Р°РЅРѕРІРѕ вЂ” РїСЂРё СЃР»РµРґСѓСЋС‰РµРј Р·Р°РїСѓСЃРєРµ РїРѕРїСЂРѕР±СѓРµРј РІРѕСЃСЃС‚Р°РЅРѕРІРёС‚СЊ РµС‘."); return
                        try: users_map = (await asyncio.to_thread(get_req, f"{DB_URL}/users.json")).json() or {}
                        except Exception: users_map = {}
                        data = (await asyncio.to_thread(get_req, f"{db_path}.json")).json()
                        if data and isinstance(data, dict) and "text" not in data:
                            chat_list.controls.clear()
                            for msg in sorted(data.values(), key=lambda x: x.get('timestamp', '')):
                                if isinstance(msg, dict) and "text" in msg: chat_list.controls.append(create_bubble(msg, users_map))
                            if chat_list.page: chat_list.update()
                        else:
                            if chat_list.page and not chat_list.controls:
                                hint = "РќР°С‡РЅРёС‚Рµ РїРµСЂРµРїРёСЃРєСѓ вЂ” СЌС‚Рѕ Р»РёС‡РЅС‹Р№ РґРёР°Р»РѕРі" if active_chat_id != "global" else "РЎРѕРѕР±С‰РµРЅРёР№ РїРѕРєР° РЅРµС‚ вЂ” РЅР°РїРёС€РёС‚Рµ РїРµСЂРІС‹Рј!"
                                chat_list.controls.append(ft.Container(content=ft.Text(hint, size=14, color="#8B9BB4" if page.theme_mode == ft.ThemeMode.DARK else "#6B7280", text_align=ft.TextAlign.CENTER), alignment=ft.Alignment.CENTER))
                                chat_list.update()
                    except: pass
                    await asyncio.sleep(2)

            SEND_COOLDOWN = 1.125  # РєСѓР»РґР°СѓРЅ РјРµР¶РґСѓ СЃРѕРѕР±С‰РµРЅРёСЏРјРё, СЃРµРєСѓРЅРґ
            send_next_allowed = 0.0
            send_in_flight = False

            async def do_send(e):
                nonlocal send_next_allowed, send_in_flight
                now = datetime.datetime.now().timestamp()
                if send_in_flight or now < send_next_allowed: return  # РєРґ РјРµР¶РґСѓ СЃРѕРѕР±С‰РµРЅРёСЏРјРё вЂ” РЅРµ РѕС‚РїСЂР°РІР»СЏРµРј
                if not new_message.value.strip(): return
                send_next_allowed = now + SEND_COOLDOWN
                send_in_flight = True
                if await maintenance_kick():
                    send_in_flight = False
                    return
                try:
                    data = {"user": current_name, "uid": current_uid, "email": current_email, "text": new_message.value.strip(), "timestamp": datetime.datetime.now().isoformat()}
                    if active_chat_id == "global": await asyncio.to_thread(post_req, f"{DB_URL}/messages.json", data)
                    else: await asyncio.to_thread(post_req, f"{DB_URL}/dms/{'_'.join(sorted([current_uid, active_chat_id]))}/messages.json", data)
                    new_message.value = ""
                except: pass
                send_in_flight = False
                page.update()
            
            send_button.on_click = lambda e: page.run_task(do_send, e)
            new_message.on_submit = lambda e: page.run_task(do_send, e)

            async def toggle_theme():
                page.theme_mode = ft.ThemeMode.LIGHT if page.theme_mode == ft.ThemeMode.DARK else ft.ThemeMode.DARK
                try: sidebar_container.bgcolor = "#1C2541" if page.theme_mode == ft.ThemeMode.DARK else "#F7F8FA"
                except Exception: pass
                page.update(); await load_chats_sidebar(); page.run_task(switch_chat, active_chat_id, active_chat_title.value)

            async def logout(e):
                nonlocal active_chat_id
                active_chat_id = None; await clear_session(); show_login()

            def open_search_dialog(e):
                search_input = ft.TextField(label="Р’РІРµРґРёС‚Рµ РЅРёРєРЅРµР№Рј")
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
                        all_users = (await asyncio.to_thread(get_req, f"{DB_URL}/users.json")).json()
                        if all_users:
                            for uid, data in all_users.items():
                                if uid != current_uid and query in data.get("display_name", "").lower():
                                    results_list.controls.append(ft.ListTile(title=ft.Text(data.get("display_name", "РќРµРёР·РІРµСЃС‚РЅС‹Р№")), on_click=lambda e, u=uid, n=data.get("display_name"): start_dm(u, n)))
                        if not results_list.controls: results_list.controls.append(ft.Text("РќРёС‡РµРіРѕ РЅРµ РЅР°Р№РґРµРЅРѕ"))
                        results_list.visible = True
                    except Exception as ex: results_list.controls.append(ft.Text(f"РћС€РёР±РєР°: {ex}")); results_list.visible = True
                    page.update()

                search_dialog = ft.AlertDialog(title=ft.Text("РџРѕРёСЃРє"), content=ft.Column([search_input, ft.Row([ft.Button("РќР°Р№С‚Рё", on_click=lambda e: page.run_task(do_search, e)), ft.TextButton("Р—Р°РєСЂС‹С‚СЊ", on_click=close_search)]), results_list], tight=True))
                
                page.overlay.append(search_dialog)
                search_dialog.open = True
                page.update()

            def open_settings(e):
                name_field = ft.TextField(label="РќРѕРІРѕРµ РёРјСЏ", value=current_name)
                pass_field = ft.TextField(label="РќРѕРІС‹Р№ РїР°СЂРѕР»СЊ", password=True)
                
                def close_settings(e):
                    settings_dialog.open = False
                    page.update()
                    
                async def save_settings(e):
                    nonlocal current_name
                    try:
                        if name_field.value.strip():
                            await asyncio.to_thread(put_req, f"{DB_URL}/users/{current_uid}.json", {"display_name": name_field.value.strip()})
                            current_name = name_field.value.strip(); page.snack_bar = ft.SnackBar(ft.Text("РРјСЏ РѕР±РЅРѕРІР»РµРЅРѕ")); page.snack_bar.open = True
                        if pass_field.value.strip():
                            res = await asyncio.to_thread(post_req, f"https://identitytoolkit.googleapis.com/v1/accounts:update?key={API_KEY}", {"idToken": user_info['idToken'], "password": pass_field.value.strip()})
                            if res.status_code == 200: page.snack_bar = ft.SnackBar(ft.Text("РџР°СЂРѕР»СЊ РѕР±РЅРѕРІР»РµРЅ")); page.snack_bar.open = True
                    except: pass
                    settings_dialog.open = False
                    page.update()
                    await load_chats_sidebar()

                settings_dialog = ft.AlertDialog(title=ft.Text("РќР°СЃС‚СЂРѕР№РєРё"), content=ft.Column([name_field, pass_field], tight=True), actions=[ft.TextButton("Р—Р°РєСЂС‹С‚СЊ", on_click=close_settings), ft.Button("РЎРѕС…СЂР°РЅРёС‚СЊ", on_click=lambda e: page.run_task(save_settings, e))])
                
                page.overlay.append(settings_dialog)
                settings_dialog.open = True
                page.update()

            async def open_requests(e):
                # РїР°РЅРµР»СЊ Р°РґРјРёРЅРёСЃС‚СЂР°С‚РѕСЂР°: СЃРїРёСЃРѕРє Р·Р°СЏРІРѕРє РЅР° РїРѕРґС‚РІРµСЂР¶РґРµРЅРёРµ РїРѕС‡С‚С‹
                try:
                    sidebar_container.width = 0
                    page.update()
                except Exception: pass
                try:
                    data = (await asyncio.to_thread(get_req, f"{DB_URL}/verify_requests.json")).json() or {}
                except Exception:
                    data = {}
                pending = []
                if isinstance(data, dict):
                    for rid, info in data.items():
                        if isinstance(info, dict) and (info.get("status") or "pending") == "pending":
                            pending.append((str(rid), str(info.get("email") or ""), str(info.get("uid") or rid), str(info.get("requested_at") or "")))
                rows = []
                if not pending:
                    rows.append(ft.Text("РќРѕРІС‹С… Р·Р°СЏРІРѕРє РЅРµС‚.", size=14))
                for rid, em, u, ts in pending:
                    async def _approve(e2, r=rid, u2=u, em2=em):
                        try:
                            raw = (await asyncio.to_thread(get_req, f"{DB_URL}/settings/verified.json")).json()
                            if isinstance(raw, str): parts = [p.strip() for p in raw.split(",") if p.strip()]
                            elif isinstance(raw, dict): parts = [str(p) for p in raw.keys()]
                            elif isinstance(raw, list): parts = [str(p) for p in raw]
                            else: parts = []
                            if u2 not in parts: parts.append(u2)
                            await asyncio.to_thread(put_req, f"{DB_URL}/settings/verified.json", ",".join(parts))
                            await asyncio.to_thread(put_req, f"{DB_URL}/verify_requests/{r}.json", {"email": em2, "uid": u2, "status": "approved", "requested_at": ts})
                            req_dialog.open = False; page.update()
                        except Exception:
                            pass
                    async def _reject(e2, r=rid, u2=u, em2=em):
                        try:
                            await asyncio.to_thread(put_req, f"{DB_URL}/verify_requests/{r}.json", {"email": em2, "uid": u2, "status": "rejected", "requested_at": ts})
                            req_dialog.open = False; page.update()
                        except Exception:
                            pass
                    rows.append(ft.Container(content=ft.Column([ft.Text(em, size=14, weight=ft.FontWeight.BOLD), ft.Text(f"uid: {u}", size=12, color="#8B9BB4")], spacing=2), border=ft.Border.all(1, "#3A4A6B" if page.theme_mode == ft.ThemeMode.DARK else "#E2E8F0"), border_radius=8, padding=8))
                    rows.append(ft.Row([ft.Button("РџРѕРґС‚РІРµСЂРґРёС‚СЊ", on_click=lambda e2, f=_approve: page.run_task(f, e2), bgcolor=ft.Colors.BLUE_400, color="white"), ft.TextButton("РћС‚РєР»РѕРЅРёС‚СЊ", on_click=lambda e2, f=_reject: page.run_task(f, e2))], spacing=10))
                def close_req(e2):
                    req_dialog.open = False; page.update()
                req_dialog = ft.AlertDialog(title=ft.Text("Р—Р°СЏРІРєРё РЅР° РїСЂРѕРІРµСЂРєСѓ"), content=ft.Container(content=ft.Column(rows, scroll=ft.ScrollMode.AUTO, tight=True), width=340), actions=[ft.TextButton("Р—Р°РєСЂС‹С‚СЊ", on_click=close_req)])
                page.overlay.append(req_dialog)
                req_dialog.open = True
                page.update()

            async def do_clear_history(e):
                chat_id = active_chat_id
                clear_dialog.open = False
                if not chat_id or chat_id == "global": return
                try:
                    await asyncio.to_thread(requests.delete, f"{DB_URL}/dms/{'_'.join(sorted([current_uid, chat_id]))}/messages.json")
                    chat_list.controls.clear()
                except Exception: pass
                page.update()

            def open_clear_dialog(e):
                clear_dialog.open = True
                page.update()

            def close_clear_dialog(e):
                clear_dialog.open = False
                page.update()

            clear_dialog = ft.AlertDialog(
                title=ft.Text("Р’С‹ С‚РѕС‡РЅРѕ С…РѕС‚РёС‚Рµ РѕС‡РёСЃС‚РёС‚СЊ РїРµСЂРµРїРёСЃРєСѓ СЃ СЌС‚РёРј РїРѕР»СЊР·РѕРІР°С‚РµР»РµРј?"),
                actions=[ft.Button("РЈРґР°Р»РёС‚СЊ", on_click=do_clear_history, bgcolor=ft.Colors.RED_400, color="white"), ft.TextButton("РћС‚РјРµРЅР°", on_click=close_clear_dialog)],
            )
            page.overlay.append(clear_dialog)

            clear_menu_button = ft.PopupMenuButton(icon=ft.Icons.MORE_VERT, visible=False, items=[ft.PopupMenuItem(content=ft.Text("РћС‡РёСЃС‚РёС‚СЊ РёСЃС‚РѕСЂРёСЋ"), on_click=open_clear_dialog)])

            async def show_chat_info(e):
                title = active_chat_title.value or "Р§Р°С‚"
                try: users_map = (await asyncio.to_thread(get_req, f"{DB_URL}/users.json")).json() or {}
                except Exception: users_map = {}
                if active_chat_id == "global":
                    participants = list(users_map.items())
                else:
                    participants = [(current_uid, {"display_name": current_name, "email": current_email}), (active_chat_id, users_map.get(active_chat_id) or {})]
                _tc = "#FFFFFF" if page.theme_mode == ft.ThemeMode.DARK else "#2D3748"
                _sc = "#8B9BB4" if page.theme_mode == ft.ThemeMode.DARK else "#6B7280"
                def user_row(uid, u):
                    name = ((u or {}).get("display_name") or "РќРµРёР·РІРµСЃС‚РЅС‹Р№")
                    _row = [ft.Text(name, size=16, color=_tc)]
                    if uid in verified_uids: _row.append(ft.Image(src=VERIFIED_BADGE_B64, width=14, height=14))
                    if uid == current_uid: _row.append(ft.Text("(РІС‹)", size=13, color=_sc))
                    return ft.ListTile(leading=ft.CircleAvatar(content=ft.Text(name[0].upper() if name else "?", color="#FFFFFF", weight=ft.FontWeight.BOLD), radius=18), title=ft.Row(_row, spacing=6))
                chat_area.content = ft.Column([
                    ft.Container(content=ft.Row([ft.IconButton(icon=ft.Icons.ARROW_BACK, on_click=close_chat_info)]), padding=10),
                    ft.Container(content=ft.Column([ft.CircleAvatar(content=ft.Text(title[0].upper() if title else "?", size=36, weight=ft.FontWeight.BOLD, color="#FFFFFF"), radius=44), ft.Container(height=10), ft.Text(title, size=22, weight=ft.FontWeight.BOLD, color=_tc), ft.Text(f"{len(participants)} СѓС‡Р°СЃС‚РЅРёРєРѕРІ", size=14, color=_sc)], horizontal_alignment=ft.CrossAxisAlignment.CENTER), alignment=ft.Alignment.CENTER),
                    ft.Container(height=10),
                    ft.ListView(controls=[user_row(u, d) for u, d in participants], expand=True)
                ], expand=True)
                page.update()

            def close_chat_info(e):
                chat_area.content = chat_view
                page.update()

            chat_view = ft.Column([
                ft.Container(content=ft.Row([ft.IconButton(icon=ft.Icons.MENU, on_click=toggle_sidebar), ft.Container(content=active_chat_title, expand=True, on_click=lambda e: page.run_task(show_chat_info, e)), clear_menu_button]), padding=10),
                chat_list,
                ft.Container(content=ft.Row([new_message, send_button]), padding=10)
            ], expand=True)
            chat_area.content = chat_view

            page.add(ft.SafeArea(ft.Row([sidebar_container, chat_area], expand=True), expand=True))
            page.update()
            page.run_task(switch_chat, "global", "РћР±С‰РёР№ С‡Р°С‚")
            page.run_task(check_update)
        except Exception as ex:
            print(f"CRITICAL ERROR in build_main_layout: {ex}")

    async def init_app():
        nonlocal user_info, current_email, current_uid, current_name, admin_uid
        try:
            if (await asyncio.to_thread(get_req, f"{DB_URL}/settings/maintenance.json")).json() in [1, "1"]:
                show_maintenance(); return
        except: pass
        
        session = await load_session()
        if session:
            try:
                res = await asyncio.to_thread(post_req, f"https://securetoken.googleapis.com/v1/token?key={API_KEY}", {"grant_type": "refresh_token", "refresh_token": session["token"]})
                if res.status_code == 200:
                    _nd = res.json()
                    user_info = {"idToken": _nd["id_token"], "refreshToken": _nd.get("refresh_token", session["token"])}
                    current_email, current_uid, current_name = session["email"], session["uid"], session["name"]
                    await save_session(_nd.get("refresh_token", session["token"]), current_email, current_uid, current_name)
                    await load_admin_uid()
                    if not (await get_email_verified() or await is_admin_approved() or (admin_uid and current_uid == admin_uid)):
                        show_verify_screen(); return
                    build_main_layout(); return
            except Exception:
                show_login(); return
        show_login()

    page.run_task(init_app)

if __name__ == "__main__":
    ft.run(main)



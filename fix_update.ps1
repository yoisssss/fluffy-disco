# fix_update.ps1 — патч beta-0.1.5: обновление внутри приложения + системный установщик
$ErrorActionPreference = 'Stop'
$enc = [System.Text.UTF8Encoding]::new($false)   # UTF-8 без BOM
Set-Location -LiteralPath $PSScriptRoot

Write-Host '== Шаг 1. Восстанавливаю чистый src/main.py из истории git =='
git checkout HEAD~2 -- src/main.py
if ($LASTEXITCODE -ne 0) { throw 'git checkout не сработал — посмотрите git log --oneline и проверьте, что два последних коммита это BOM-фикс и UrlLauncher-фикс' }

Write-Host '== Шаг 2. Правлю main.py =='
$t = [IO.File]::ReadAllText('src\main.py', $enc)

if ($t -notmatch 'page\.run_task\(download_update\)') {
    throw 'В main.py не найдена строка page.run_task(download_update) — пришлите содержимое src/main.py, поправлю вручную'
}

# кнопка теперь запускает новый поток обновления
$t = $t.Replace('page.run_task(download_update)', 'page.run_task(run_update, page)')

# версия: beta-0.1.3 (после восстановления) -> beta-0.1.5
$t = $t.Replace('beta-0.1.3', 'beta-0.1.5').Replace('beta-0.1.4', 'beta-0.1.5')

$block = @'

# ================= Автообновление (beta-0.1.5) =================
import os
import tempfile
import httpx
import asyncio

try:
    from flet_apk_installer import FletApkInstaller
    _APK_INSTALLER_OK = True
except Exception:
    _APK_INSTALLER_OK = False


async def run_update(page):
    """Скачивает APK внутри приложения и открывает системный установщик."""
    if not _APK_INSTALLER_OK:
        page.open(ft.SnackBar(ft.Text("Обновление доступно в Android-версии приложения")))
        return

    fname = UPDATE_URL.split("/")[-1].split("?")[0] or "update.apk"
    save_path = ""
    try:  # сначала пробуем общую папку "Загрузки"
        dl_dir = "/storage/emulated/0/Download"
        probe = os.path.join(dl_dir, fname)
        with open(probe, "wb") as f:
            f.write(b"")
        save_path = probe
    except Exception:  # если система запретила — во внутреннюю папку приложения
        save_path = os.path.join(tempfile.gettempdir(), fname)

    bar = ft.ProgressBar(width=400)
    dlg = ft.AlertDialog(title=ft.Text("Скачивание обновления"), content=bar, modal=True)
    page.open(dlg)

    try:
        async with httpx.AsyncClient(follow_redirects=True, timeout=120) as client:
            async with client.stream("GET", UPDATE_URL) as r:
                r.raise_for_status()
                total = int(r.headers.get("content-length", "0") or 0)
                done = 0
                last = -1.0
                with open(save_path, "wb") as f:
                    async for chunk in r.aiter_bytes(65536):
                        f.write(chunk)
                        done += len(chunk)
                        if total and done / total - last >= 0.05:
                            last = done / total
                            bar.value = last
                            page.update()
        page.close(dlg)

        installer = FletApkInstaller(
            on_success=lambda m: page.open(ft.SnackBar(ft.Text("Приложение установлено"))),
            on_error=lambda m: page.open(ft.SnackBar(ft.Text("Ошибка установки: " + str(m)))),
        )
        page.overlay.append(installer)
        page.update()
        await asyncio.sleep(0.5)
        installer.path = save_path
        installer.install()
    except Exception as ex:
        page.close(dlg)
        page.open(ft.SnackBar(ft.Text("Не удалось скачать обновление: " + str(ex))))
# =============== конец блока автообновления ===============
'@

$t = $t + "`r`n" + $block
[IO.File]::WriteAllText('src\main.py', $t, $enc)
Write-Host 'main.py обновлён'

Write-Host '== Шаг 3. Правлю pyproject.toml =='
$p = [IO.File]::ReadAllText('pyproject.toml', $enc)

if ($p -notmatch 'flet-apk-installer') {
    $p = $p.Replace('dependencies = [', "dependencies = [`r`n    'flet-apk-installer',")
}

if ($p -match 'tool\.flet\.android\.permission') {
    if ($p -notmatch 'REQUEST_INSTALL_PACKAGES') {
        $p = [regex]::Replace($p, '(\[tool\.flet\.android\.permission\])', "`$1`r`n'android.permission.REQUEST_INSTALL_PACKAGES' = true")
    }
} else {
    $p = $p + "`r`n[tool.flet.android.permission]`r`n'android.permission.INTERNET' = true`r`n'android.permission.REQUEST_INSTALL_PACKAGES' = true`r`n"
}

$p = $p.Replace('beta-0.1.3', 'beta-0.1.5').Replace('beta-0.1.4', 'beta-0.1.5')
[IO.File]::WriteAllText('pyproject.toml', $p, $enc)
Write-Host 'pyproject.toml обновлён'

Write-Host '== Шаг 4. Запись в CHAT_LOG.md =='
$log = '- Версия beta-0.1.5: обновление скачивается внутри приложения с прогресс-баром, APK открывается системным установщиком через flet-apk-installer. Восстановлена кодировка main.py после порчи кодировкой Windows-1251.'
[IO.File]::AppendAllText('CHAT_LOG.md', $log + "`r`n", $enc)

Write-Host ''
Write-Host 'Готово. Теперь проверьте файлы и выполните git add -A; git commit; git push'

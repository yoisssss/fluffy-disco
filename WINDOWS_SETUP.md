# Сборка Windows-приложения (портативный EXE)

Windows-версия Aiva собирается автоматически при каждом push в `main`
workflow `.github/workflows/build-windows.yml`, а также запускается вручную
через **Run workflow**.

## Что делает workflow

1. На `windows-latest` ставит Flet, PyInstaller и зависимости приложения.
2. `tools/package_windows.py` запускает `flet pack src/main.py` (PyInstaller в
   режиме `--onefile` с клиентом Flet) и получает один самодостаточный файл
   `build/windows-portable/aiva-windows.exe`. Установщик Inno Setup больше не
   используется: приложение не устанавливается в систему.
3. Проверяет PE-заголовок, размер, метаданные (`ProductName = Aiva`,
   `ProductVersion = beta-0.5.3`) и запускает `aiva-windows.exe --self-test` —
   распаковка и импорт зависимостей без открытия окна.
4. Если в GitHub Secrets заданы `WINDOWS_CERTIFICATE_BASE64` и
   `WINDOWS_CERTIFICATE_PASSWORD`, шаг «Sign portable EXE (optional)» подписывает
   файл через `signtool` (SHA-256 + timestamp) и проверяет подпись. Без секретов
   шаг пропускается, EXE остаётся неподписанным.
5. Загружает артефакт `aiva-windows-exe` и прикрепляет тот же файл к GitHub
   Release с APK/IPA под именем `aiva-windows.exe`, а также считает и
   публикует рядом `aiva-windows.exe.sha256` (SHA-256 выводится в лог и
   попадает в тело релиза).
6. Номер релиза — тег `v<номер запуска Android-сборки>`: workflow находит запуск
   `build.yml` для того же коммита через Actions API и ждёт создания релиза.

Постоянная ссылка на портативный EXE из последнего релиза:

```
https://github.com/yoisssss/fluffy-disco/releases/latest/download/aiva-windows.exe
```

Ссылка на конкретную сборку:
`https://github.com/yoisssss/fluffy-disco/releases/download/v149/aiva-windows.exe`
(номер релиза меняется с каждой сборкой).

## Запуск на Windows

- Требуется Windows 10/11 x64 (на Windows on ARM запускается через эмуляцию
  x64).
- Скачайте один файл `aiva-windows.exe` и запустите его — установка, права
  администратора и мастер установки не нужны. Можно запускать из «Загрузок» или
  с флешки. При первом запуске однофайловый PyInstaller распаковывает временные
  файлы.
- Портативная сборка не пишет в реестр и не создаёт деинсталлятор; данные
  аккаунта и чаты хранятся в Firebase.
- Для обновления скачайте новый `aiva-windows.exe` и замените старый файл.
  Встроенный апдейтер для Windows сохраняет новый EXE в «Загрузки» как
  `aiva_update.exe` и запускает его.
- Апдейтер не полагается на подпись Windows (она опциональна для сборки):
  файл скачивается в приватную временную папку с ограничением размера, затем
  SHA-256 сверяется с `/settings/update_sha256` в Realtime Database. Если хеш
  не задан или не совпал, запуск прерывается и показывается ошибка. SHA-256
  должен быть опубликован администратором в `settings/update_sha256` (строка
  64 hex-символа или объект с ключами `windows`/`android`/`ios`); для Windows
  также публикуется `aiva-windows.exe.sha256` рядом с релизом.

## SmartScreen и подпись кода

- Неподписанный EXE без накопленной репутации часто вызывает предупреждение
  Windows SmartScreen / Microsoft Defender SmartScreen. Это не означает вирус:
  системе незнаком издатель и хеш файла. Нажмите **«Подробнее» → «Выполнить в
  любом случае»**.
- Чтобы SmartScreen не предупреждал пользователей, EXE нужно подписывать
  доверенным сертификатом подписи кода (Code Signing, OV/EV, или через Azure
  Trusted Signing). Самоподписанный сертификат на чужих компьютерах предупреждение
  не убирает.
- **Подпись в CI без хранения секретов в репозитории.** Получите сертификат в
  виде PFX (сертификат + закрытый ключ), переведите файл в base64:
  `powershell [Convert]::ToBase64String([IO.File]::ReadAllBytes("cert.pfx"))`
  и добавьте в GitHub → **Settings → Secrets and variables → Actions**:
  - `WINDOWS_CERTIFICATE_BASE64` — base64 PFX-файла;
  - `WINDOWS_CERTIFICATE_PASSWORD` — пароль PFX.

  Сам PFX, пароль и сертификат никогда не коммитьте (`.gitignore` уже исключает
  `*.b64`, `*.pfx` не храните в репозитории). Workflow декодирует PFX во
  временную папку раннера, подписывает `build/windows-portable/aiva-windows.exe`
  командой `signtool sign /fd SHA256 /td SHA256 /tr http://timestamp.digicert.com`
  и проверяет `Get-AuthenticodeSignature` (`Status = Valid`) перед загрузкой
  артефакта и релиза; временный PFX удаляется.
- EV-сертификат или Azure Trusted Signing дают репутацию SmartScreen сразу;
  с OV-сертификатом репутация набирается со временем при постоянной подписи
  каждого релиза. При смене сертификата или пересборке файла репутация начинается
  заново. Для Azure Trusted Signing замените шаг «Sign portable EXE (optional)» на
  официальный шаг/action Trusted Signing; ключи так же храните только в секретах.
- Без настроенных секретов сборка остаётся неподписанной (workflow явно пишет об
  этом в лог) и всё равно пригодна для запуска после подтверждения SmartScreen.

## Версия и обновления

- Актуальная версия — `beta-0.5.3` в `pyproject.toml` и `APP_VERSION` в
  `src/main.py`. Для метаданных EXE она переводится в числовой вид:
  `beta-0.5.3` → `FileVersion 0.5.3.0`, при этом `ProductVersion = beta-0.5.3`.
  Буквенный компонент после цифр поддерживается как продолжение версии:
  `beta-0.2.b` → `0.2.11.0` (`a` → 10, `b` → 11 и т. д.).
- В Firebase `/settings/version` для этой сборки выставляется `beta-0.5.3`.
  Старые Android-клиенты `beta-0.2.9` сравнивают только числовую часть и видят
  `0.5.3 > 0.2.9`, поэтому получают диалог обновления; новый `version_tuple`
  также корректно сравнивает буквенные суффиксы (`beta-0.2.b` > `beta-0.2.9`).
- Windows-клиент при появлении более новой версии в `/settings/version`
  предлагает скачать портативный EXE `aiva-windows.exe` из последнего релиза,
  сохраняет его во временную папку, проверяет SHA-256 по
  `/settings/update_sha256` и только после успешной проверки открывает через
  `os.startfile`. Android-клиент по-прежнему скачивает `messenger.apk`,
  проверяет SHA-256 и открывает системный установщик; iOS показывает диалог
  обновления, кнопка «Скачать» открывает `https://clck.ru/3XmPXK` во внешнем
  браузере (без загрузки IPA внутри приложения).
- Используются только Firebase/Google-сервисы; собственного бэкенда и Firebase
  Storage нет. Секреты и ключи подписи в репозиторий не попадают.

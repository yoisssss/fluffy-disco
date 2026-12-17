# Сборка iOS IPA

Android-сборка APK остаётся без изменений (`.github/workflows/build.yml`).
Дополнительно `.github/workflows/build-ios.yml` автоматически собирает `.ipa` на
`macos-latest` при каждом push в `main` (и запускается вручную через **Run workflow**).

## Что получается

В артефактах запуска GitHub Actions (`Build iOS IPA` → `aiva-ios-ipa`) лежит
файл `aiva-ios-unsigned.ipa` или подписанный `.ipa`, если в репозитории настроены
секреты подписи Apple.

Кроме того, собранный `.ipa` автоматически прикрепляется к тому же GitHub
Release, в котором лежит Android APK. В одном релизе всегда два файла:
`messenger.apk` и `aiva-ios.ipa`.

Постоянная ссылка на IPA из последнего релиза:

```
https://github.com/LevMinecraft/fluffy-disco/releases/latest/download/aiva-ios.ipa
```

Она всегда ведёт на самую свежую сборку, потому что IPA и APK публикуются
вместе. Ссылка на конкретную сборку выглядит так:
`https://github.com/LevMinecraft/fluffy-disco/releases/download/v139/aiva-ios.ipa`
(номер релиза меняется с каждой сборкой).

### Как установить через AltStore (iPhone у друга)

AltStore сам подписывает приложение через Apple ID, поэтому тип сертификата не
важен — подойдёт бесплатный Apple ID (подпись на 7 дней, обновляется через
AltStore/AltServer) или платный Apple Developer (дольше).

1. Друг открывает ссылку выше в Safari на iPhone и сохраняет `aiva-ios.ipa` в
   «Файлы».
2. Открывает AltStore → **My Apps** → **+** и выбирает сохранённый
   `aiva-ios.ipa`.
3. Если AltStore просит подключение к AltServer — запустить AltServer на ПК в
   той же сети (или подключить iPhone кабелем) и повторить установку.
4. При первом запуске: **Настройки → Основные → VPN и управление устройством**
   → доверять профилю разработчика.

Подпись обновляется в AltStore (вручную или через AltServer по Wi‑Fi), пока
подключение к Apple ID активно.

- Версия в `Info.plist` берётся из `pyproject.toml` в числовом виде:
  `beta-0.2.7` → `0.2.7`.
- Номер сборки (build number) — номер запуска GitHub Actions.
- `/settings/version` в Firebase не меняется (`beta-0.2.0`).
- На iOS отключены Android-обновления через APK и `FletApkInstaller`:
  при новой версии показывается сообщение об обновлении через App Store/TestFlight.

## Неподписанный IPA

Если Apple-секреты не заданы, workflow собирает Xcode Archive без подписи
и упаковывает приложение в `aiva-ios-unsigned.ipa`.

Такой файл **нельзя установить на iPhone напрямую**. Его можно переподписать на
Windows через Sideloadly/AltStore с помощью Apple ID (бесплатная подпись живёт
7 дней и требует периодической переустановки) или использовать для проверки
структуры сборки.

## Подписанный IPA (Apple Developer)

Для установки на iPhone через TestFlight/App Store или Ad Hoc нужен платный
Apple Developer Program (99 $/год) и секреты репозитория.
Если заданы `IOS_SIGNING_CERTIFICATE_B64`, `IOS_PROVISIONING_PROFILE_B64` и
`IOS_TEAM_ID`, workflow автоматически импортирует сертификат и профиль в keychain
и собирает подписанный `.ipa`.

### Секреты GitHub

Добавить в **Settings → Secrets and variables → Actions**:

| Секрет | Обязателен | Что содержит |
| --- | --- | --- |
| `IOS_SIGNING_CERTIFICATE_B64` | да (для подписи) | `.p12` сертификат Apple Distribution в base64 |
| `IOS_SIGNING_CERTIFICATE_PASSWORD` | да (для подписи) | пароль от `.p12` |
| `IOS_PROVISIONING_PROFILE_B64` | да (для подписи) | `.mobileprovision` в base64 |
| `IOS_TEAM_ID` | да (для подписи) | Team ID из Apple Developer Account |
| `IOS_EXPORT_METHOD` | нет | метод экспорта Xcode, по умолчанию `app-store-connect`; для Ad Hoc — `release-testing`, для In-House (Enterprise) профиля — `enterprise` |
| `IOS_SIGNING_CERTIFICATE` | нет | имя сертификата, по умолчанию `Apple Distribution`; для In-House это может быть `iPhone Distribution: ...` |

Получить base64 в PowerShell:

```powershell
[Convert]::ToBase64String([IO.File]::ReadAllBytes("C:\path\cert.p12")) | Set-Clipboard
```

Или через `gh`:

```powershell
gh secret set IOS_SIGNING_CERTIFICATE_B64 --body ([Convert]::ToBase64String([IO.File]::ReadAllBytes("C:\path\cert.p12")))
gh secret set IOS_SIGNING_CERTIFICATE_PASSWORD
gh secret set IOS_PROVISIONING_PROFILE_B64 --body ([Convert]::ToBase64String([IO.File]::ReadAllBytes("C:\path\profile.mobileprovision")))
gh secret set IOS_TEAM_ID
```

### Автоматические проверки подписи

Workflow проверяет подпись в два этапа:

1. **До сборки (`Preflight check iOS signing certificate and profile`):**
   - `.p12` открывается паролем, содержит приватный ключ и сертификат;
   - срок действия сертификата не истёк, OU совпадает с `IOS_TEAM_ID`, а CN — с
     `IOS_SIGNING_CERTIFICATE`; статус отзыва проверяется через Apple OCSP
     (отозванный сертификат отклоняется до сборки);
   - provisioning profile не истёк, его Team ID совпадает с `IOS_TEAM_ID`, а
     `application-identifier` покрывает `com.nonghyup.nheconomy.mdm`;
   - после импорта в keychain есть валидная signing identity для настроенного
     сертификата.
2. **После сборки (`Verify IPA`)** для подписанного IPA:
   - проверяются структура архива, `Info.plist` (`CFBundleIdentifier` и
     `CFBundleShortVersionString`), наличие `_CodeSignature/CodeResources`;
   - встроенный `embedded.mobileprovision` совпадает по UUID с установленным
     профилем и покрывает bundle ID;
   - `codesign --verify --deep --strict` подтверждает целостность подписи;
   - `Identifier`, `TeamIdentifier` и `Authority` соответствуют приложению,
     команде и сертификату;
   - entitlements приложения содержат ожидаемый `application-identifier`.

### Где взять сертификат и профиль

1. Оформить Apple Developer Program.
2. В Apple Developer → Certificates, Identifiers & Profiles создать App ID
   `com.nonghyup.nheconomy.mdm` (iOS bundle ID; Android-приложение остаётся
   `com.yoisss.messenger`).
3. Создать сертификат **Apple Distribution** или **iPhone Distribution**
   (In-House/Enterprise) и экспортировать его из Keychain Access (на Mac) в `.p12`
   с паролем.
4. Создать provisioning profile для App ID `com.nonghyup.nheconomy.mdm`
   (App Store Connect для TestFlight/App Store, Ad Hoc для `release-testing` или
   In-House/Enterprise для `enterprise`).
5. Добавить секреты выше и запустить workflow (или сделать push в `main`).

Готовый `.ipa` появится в артефакте `aiva-ios-ipa` и в общем релизе вместе
с APK (файл `aiva-ios.ipa`). Для TestFlight его можно загрузить через приложение
**Transporter** на macOS или позже добавить автоматическую загрузку в
App Store Connect по API-ключу.

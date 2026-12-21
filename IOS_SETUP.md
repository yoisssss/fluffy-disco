# Сборка iOS IPA и веб-ярлык (PWA)

Android-сборка APK остаётся без изменений (`.github/workflows/build.yml`).

## iOS: неподписанный IPA

`.github/workflows/build-ios.yml` при каждом push в `main` (и вручную через
**Run workflow**) собирает **неподписанный** IPA на `macos-latest`:

1. `flet build ipa` запускается без параметров подписи (`--no-codesign`),
   секреты сертификата workflow не использует.
2. Xcode Archive упаковывается в `build/ipa/aiva-ios-unsigned.ipa`.
3. Проверяются структура архива, `Info.plist` (`CFBundleIdentifier =
   com.yoisss.aiva`, `CFBundleShortVersionString = 0.6.0`) и
   `CFBundleVersion`.
4. IPA загружается в артефакт `aiva-ios-ipa` и прикрепляется к тому же GitHub
   Release, что и Android APK, под именем `aiva-ios.ipa`; рядом публикуется
   `aiva-ios.ipa.sha256`.

Постоянная ссылка на IPA из последнего релиза:

```
https://github.com/yoisssss/fluffy-disco/releases/latest/download/aiva-ios.ipa
```

Ссылка на конкретную сборку:
`https://github.com/yoisssss/fluffy-disco/releases/download/v143/aiva-ios.ipa`
(номер релиза меняется с каждой сборкой).

### Как установить неподписанный IPA на iPhone

Сам по себе неподписанный IPA не устанавливается на iPhone. Его нужно
переподписать на устройстве или ПК с помощью Apple ID:

- **AltStore / SideStore** — установить AltStore (или SideStore) на iPhone,
  открыть **My Apps → +**, выбрать сохранённый `aiva-ios.ipa` и войти своим
  Apple ID. Для AltStore может понадобиться AltServer на ПК в той же сети или
  подключение кабелем.
- **Sideloadly** на Windows — подключить iPhone, перетащить `aiva-ios.ipa`,
  указать Apple ID и нажать Start.
- При первом запуске: **Настройки → Основные → VPN и управление устройством**
  → доверять профилю разработчика.

Бесплатный Apple ID даёт персональную подпись на 7 дней; затем приложение нужно
переподписать/обновить через AltStore/SideStore/Sideloadly. Платный Apple
Developer Program позволяет подписывать дольше (Ad Hoc/TestFlight/App Store).

Секреты `IOS_SIGNING_CERTIFICATE_B64`, `IOS_SIGNING_CERTIFICATE_PASSWORD`,
`IOS_PROVISIONING_PROFILE_B64`, `IOS_TEAM_ID`, `IOS_EXPORT_METHOD`,
`IOS_SIGNING_CERTIFICATE` могут оставаться в настройках GitHub, но текущий
workflow их не читает и подпись не выполняет. Приложенный ранее сертификат
отозван Apple (OCSP `revoked`), поэтому автоматическая подпись была убрана.

### Версия и обновления

- Версия в `Info.plist` берётся из `pyproject.toml` в числовом виде:
  `beta-0.6.0` → `0.6.0` (буквенный компонент после цифр тоже считается
  продолжением версии: например, `beta-0.3.a` → `0.3.10`, `a` → 10,
  `b` → 11 и т. д.).
- Номер сборки (build number) — номер запуска GitHub Actions.
- `/settings/version` в Firebase workflow не меняет; для релиза `beta-0.6.0`
  в БД выставляется `beta-0.6.0`, чтобы старые клиенты `beta-0.2.9` увидели
  обновление.
- Bundle id приложения — `com.yoisss.aiva` (в `pyproject.toml`,
  `build-ios.yml` и проверке `Info.plist`).
- На iOS отключены Android-обновления через APK и `FletApkInstaller`:
  при новой версии в приложении показывается диалог со ссылкой на IPA, кнопка
  «Скачать» открывает `https://clck.ru/3XmPXK` во внешнем браузере.
- Если версия приложения отстаёт от `/settings/version` на 3 и более версии
  (или у приложения более старые major/minor), показывается блокирующий экран
  «Версия устарела.» / «Обновите приложение.» с кнопкой «Обновить»: на iOS она
  открывает `https://clck.ru/3XmPXK` во внешнем браузере, на Windows/Android
  запускает загрузку обновления, в веб-версии перезагружает приложение.
- После прикрепления IPA к релизу workflow отправляет сообщение в Telegram
  (`TG_BOT_TOKEN`, `TG_CHAT_ID`) о готовой iOS-сборке со ссылкой на IPA.

## PWA и ярлык сайта на iPhone

`.github/workflows/deploy-web.yml` собирает веб-версию и публикует её на
GitHub Pages: `https://yoisssss.github.io/fluffy-disco/`. Публичный адрес
сайта — <http://aiva.strangled.net/> (FreeDNS-фреймсет, который открывает
веб-версию с GitHub Pages; лендинг на GitHub Pages — `/fluffy-disco/site/`).

После сборки `tools/add_pwa.py` (и `tools/add_spinner.py` для загрузочного
экрана):

- проверяет `manifest.json` и иконки (192×192, 512×512 и maskable), задаёт
  `display: standalone`, `start_url`/`scope` для `/fluffy-disco/`, чёрные
  `background_color` и `theme_color`, `short_name: Aiva`;
- создаёт из иконки приложения `icons/apple-touch-icon-180.png` (180×180, без
  прозрачности) и подключает её;
- добавляет в `index.html` метатеги `theme-color`,
  `apple-mobile-web-app-capable`, `apple-mobile-web-app-status-bar-style`,
  `apple-mobile-web-app-title` и ссылку на manifest;
- создаёт `sw.js` с network-only обработчиком (без precache) и регистрирует его
  через внешний `aiva-pwa.js`, чтобы после обновлений сайта не залипала старая
  версия из кеша;
- добавляет в `index.html` Content-Security-Policy (`default-src 'self'`,
  `script-src` с хешами инлайн-скриптов и `'wasm-unsafe-eval'`, без
  `unsafe-inline`/`unsafe-eval` для скриптов; `connect-src` только к Firebase
  Auth/RTDB и DNS-сервисам). Веб-сборка собирается с `--no-cdn`, поэтому
  сторонние CDN не нужны;
- веб-клиент хранит сессию только в памяти страницы: refresh token не пишется в
  `localStorage`, IndexedDB или `SharedPreferences`, после перезагрузки нужно
  войти заново. Старые сохранённые ключи удаляются внешним `aiva-pwa.js`.

Как добавить ярлык на iPhone:

1. Открыть веб-версию в **Safari**: `http://aiva.strangled.net/` (или
   напрямую `https://yoisssss.github.io/fluffy-disco/`).
2. Нажать **Поделиться** → **На экран «Домой»**.
3. Оставить имя **Aiva** и нажать **Добавить**.

Появится отдельная иконка Aiva, запускающая сайт в полноэкранном
standalone-режиме. Ограничения: веб-версии нужен интернет, а фоновые
уведомления в PWA работают иначе, чем у нативного приложения; это дополнение,
а не замена подписанному IPA/TestFlight.

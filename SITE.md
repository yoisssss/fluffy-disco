# Сайт Aiva Messenger

Отдельная статическая страница-визитка лежит в `site/` и публикуется
вместе с веб-версией на GitHub Pages.

## Адреса

- Публичный адрес сайта: <http://aiva.strangled.net/> (FreeDNS-фреймсет:
  корень открывает веб-версию с GitHub Pages, `/site/` — лендинг; HTTPS на
  `aiva.strangled.net` не работает, только `http://`). После смены ника
  цель фреймсета нужно обновить на новый GitHub Pages URL.
- **Известный риск HTTP:** лендинг и веб-версия по `http://aiva.strangled.net/`
  передаются без TLS. Пароль, токены Firebase и содержимое переписки могут быть
  перехвачены или изменены активным MITM в сети. Адрес пока сохранён как есть;
  для безопасного использования открывайте HTTPS-адрес GitHub Pages
  <https://yoisssss.github.io/fluffy-disco/> и по возможности настройте
  HTTPS-прокси/редирект для кастомного домена.
- Веб-приложение (PWA) на GitHub Pages: <https://yoisssss.github.io/fluffy-disco/>
- Лендинг на GitHub Pages: <https://yoisssss.github.io/fluffy-disco/site/>

## Что есть на странице

- Тёмно-белый космический дизайн; на фоне крутится чёрная дыра
  (`site/assets/blackhole.mp4`, 960×540, 24 fps, 790 КБ, без звука,
  зациклена, с постером). Для экранов до 720 px используется облегчённый
  `site/assets/blackhole-mobile.mp4` (640×360, 563 КБ).
- Скорость: сначала рисуется лёгкий постер и страница, видео подгружается
  после `load` в простое (или по таймауту), на мобильных берётся мобильный
  файл; при `Save-Data`, медленном соединении или `prefers-reduced-motion`
  остаётся постер. Убраны дорогие `backdrop-filter`, фильтры на видео и
  размытие hero-свечения; звёзды на мобильных статичны, скролл-обработчик
  обновляет шапку не чаще кадра.
- Первый экран с названием **Aiva**, коротким описанием и кнопкой «Скачать».
- Блок «Возможности» из четырёх карточек: чаты, фото/видео/файлы, стикеры и
  реакции, уведомления и присутствие.
- Актуальная версия и тег релиза подставляются при сборке/деплое: в исходном
  `site/index.html` стоят плейсхолдеры `{{APP_VERSION}}` и `{{RELEASE_TAG}}`,
  а `tools/prepare_site.py` берёт версию из `pyproject.toml`, тег последнего
  релиза GitHub и SHA-256 из `*.sha256`-файлов релиза. Ручных `beta-0.4.2` и
  `v155` в исходниках сайта нет. В `canonical` и `og:url` указан
  `http://aiva.strangled.net/`; `og:image` оставлен прямым URL GitHub Pages,
  потому что кастомный домен отдаёт фреймсет даже для путей к ассетам.
- В `site/index.html` заданы обязательные `<meta http-equiv="Content-Security-Policy"
  content="default-src 'self'; img-src 'self' data:; media-src 'self'; style-src 'self'; script-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'">`
  и `<meta name="referrer" content="strict-origin-when-cross-origin">`.
  Инлайн-скриптов и стилей на лендинге нет; все внешние ссылки и динамически
  добавляемые ссылки с `target="_blank"` получают `rel="noopener noreferrer"`.
- В блоке релизов рядом с кнопками скачивания публикуются SHA-256 для Windows,
  Android и iOS (плейсхолдеры `{{SHA256_WINDOWS}}`, `{{SHA256_ANDROID}}`,
  `{{SHA256_IOS}}`) и машинно-читаемый `releases.json`; если релизный
  `.sha256`-файл ещё не опубликован, выводится «не опубликован». В исходниках
  `site/` хеши не хранятся.
- Блок «Релизы»: Windows (портативный однофайловый `.exe` без установки и
  мастера установки, с предупреждением о SmartScreen и подписи кода), iPhone
  (`.ipa`), Android (`.apk`) и «Сайт» (веб-версия / PWA на
  `http://aiva.strangled.net/`). Ссылки на файлы ведут на последний релиз
  GitHub.
- Кнопки «Скачать» в шапке и на первом экране прокручивают к `#releases`;
  скачивание начинается только из карточек релизов.
- Кнопка iPhone открывает предупреждение: `.ipa` нужно самостоятельно
  подписывать через ESign (e-sign), подпись со временем перестаёт работать.
  Там же объяснён простой путь для iPhone — открыть веб-версию в Safari и
  добавить её на экран «Домой» («Поделиться» → «На экран „Домой“»), без
  ESign и сертификатов. Кнопка «Открыть веб-версию» сделана основной.
- Подвал «сделан by yoisss ❤».

Все шрифты (Manrope, Unbounded) и иконки лежат локально в `site/assets/`,
внешних загрузок со сторонних доменов нет. Шрифты распространяются по OFL,
тексты лицензий лежат рядом в `site/assets/fonts/`.

## Локальный просмотр

```powershell
python -m http.server 8765 --directory site
```

Открыть <http://127.0.0.1:8765/>.

## Публикация

`.github/workflows/deploy-web.yml` собирает Flutter-версию в `build/web`,
затем шагом «Add landing page» копирует `site/.` в `build/web/site/` и
загружает общий артефакт на GitHub Pages. Поэтому веб-приложение остаётся
по адресу `/fluffy-disco/`, а лендинг доступен по `/fluffy-disco/site/`;
канонический адрес сайта в разметке — `http://aiva.strangled.net/`.
Перед сборкой workflow копирует `src/main_web.py` в `src/main.py` и проверяет
его через `compileall` и AST smoke-check. После копирования сайта
`tools/prepare_site.py` подставляет версию, тег последнего релиза и SHA-256
артефактов (скачанные из `releases/latest/download/*.sha256`) и создаёт
`releases.json`. Вспомогательные скрипты лежат в `tools/`:
`tools/add_spinner.py`, `tools/add_pwa.py`, `tools/prepare_site.py`.

Если нужно перепубликовать только сайт, не запуская сборки приложений и
новый релиз:

```powershell
git commit --allow-empty -m "Redeploy site [skip ci]"
git push origin main
gh workflow run deploy-web.yml --ref main
```

## Проверки

```powershell
python -m pytest -q tests/test_site.py
node --check site/app.js
```

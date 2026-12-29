# Aiva на iPhone

## Как скачать IPA

Скачать последнюю версию можно здесь:

- на лендинге: <https://yoisssss.github.io/fluffy-disco/site/> → карточка **iPhone**;
- напрямую: <https://github.com/yoisssss/fluffy-disco/releases/latest/download/aiva-ios.ipa>;
- на странице релизов: <https://github.com/yoisssss/fluffy-disco/releases/latest>.

Файл `aiva-ios.ipa` неподписанный: iOS не устанавливает такие файлы в один клик,
поэтому перед установкой его нужно подписать самостоятельно.

## Как установить на iPhone

- **ESign (e-sign)** — сохранить `aiva-ios.ipa` на iPhone, открыть ESign и
  подписать файл своим Apple ID.
- **AltStore / SideStore** — установить AltStore (или SideStore) на iPhone,
  открыть **My Apps → +**, выбрать сохранённый `aiva-ios.ipa` и войти своим
  Apple ID. Для AltStore может понадобиться AltServer на ПК в той же сети или
  подключение кабелем.
- **Sideloadly** на Windows — подключить iPhone, перетащить `aiva-ios.ipa`,
  указать Apple ID и нажать Start.

При первом запуске откройте **Настройки → Основные → VPN и управление
устройством** и доверьте профилю разработчика.

Бесплатный Apple ID даёт персональную подпись на 7 дней; затем приложение нужно
переподписать через ESign / AltStore / SideStore / Sideloadly. Платный Apple
Developer Program позволяет подписывать дольше.

## PWA вместо IPA

Если не хочется возиться с подписью, Aiva можно установить как веб-приложение:

1. Открыть <https://yoisssss.github.io/fluffy-disco/> в **Safari**.
2. Нажать **Поделиться** → **На экран «Домой»**.
3. Оставить имя **Aiva** и нажать **Добавить**.

На главном экране появится иконка Aiva, которая открывает мессенджер в
полноэкранном режиме. Для работы нужен интернет, а фоновые уведомления в PWA
работают иначе, чем в нативном приложении.

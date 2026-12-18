# Сборка Windows-приложения (EXE)

Windows-версия Aiva собирается автоматически при каждом push в `main`
workflow `.github/workflows/build-windows.yml`, а также запускается вручную
через **Run workflow**.

## Что делает workflow

1. На `windows-latest` устанавливает Flet и собирает desktop-приложение:
   `flet build windows --yes --artifact Aiva`.
   Результат — папка `build/windows` с `Aiva.exe`, библиотеками и данными
   приложения.
2. `tools/package_windows.py` проверяет сборку, готовит иконку и запускает
   Inno Setup (`tools/windows_installer.iss`), получая установщик
   `build/windows-installer/aiva-windows.exe`.
3. Workflow проверяет, что установщик является PE-файлом, и выполняет
   тихую установку в `RUNNER_TEMP` с проверкой появления `Aiva.exe`.
4. Установщик загружается как артефакт `aiva-windows-exe` и прикрепляется
   к тому же GitHub Release, что и `messenger.apk` / `aiva-ios.ipa`, под
   именем `aiva-windows.exe`.
5. Номер релиза — тег `v<номер запуска Android-сборки>`: Windows-workflow
   находит запуск `build.yml` для того же коммита через Actions API и ждёт
   создания релиза, как это делает iOS-workflow.

Постоянная ссылка на установщик из последнего релиза:

```
https://github.com/LevMinecraft/fluffy-disco/releases/latest/download/aiva-windows.exe
```

Ссылка на конкретную сборку:
`https://github.com/LevMinecraft/fluffy-disco/releases/download/v148/aiva-windows.exe`
(номер релиза меняется с каждой сборкой).

## Установка на Windows

- Требуется Windows 10/11 x64 (приложение собрано как x64; на Windows on ARM
  запускается через эмуляцию x64).
- Скачайте `aiva-windows.exe` и запустите установщик. Он ставится для
  текущего пользователя без прав администратора и создаёт ярлык **Aiva**
  в меню «Пуск» (ярлык на рабочем столе можно отметить в установщике).
- Установщик и приложение не подписаны сертификатом, поэтому Windows
  SmartScreen / антивирус может предупредить при первом запуске —
  выберите «Подробнее → Выполнить в любом случае».
- Удалить приложение можно через **Параметры → Приложения** или
  `unins000.exe` в папке установки. Пользовательские данные Firebase при
  этом не удаляются.

## Версия и обновления

- Версия остаётся `beta-0.2.b` в `pyproject.toml` и `APP_VERSION` в
  `src/main.py`; `/settings/version` в Firebase Windows-workflow не меняет.
- Для метаданных Windows-исполняемого файла и установщика версия
  переводится в числовой вид: `beta-0.2.b` → `0.2.11.0` (буквенный
  компонент после цифр продолжает версию: `a` → 10, `b` → 11 и т. д.).
- При появлении более новой версии в `/settings/version` Windows-клиент
  предлагает скачать установщик `aiva-windows.exe` из последнего релиза и
  открывает его через `os.startfile` (Android-клиент по-прежнему скачивает
  `messenger.apk`, iOS показывает сообщение об обновлении).
- Используются только Firebase/Google-сервисы; собственного бэкенда и
  Firebase Storage нет. Секреты и ключи подписи в репозиторий не попадают.

# TechQuest: Industrial Frontier

**Технологии, исследование мира и совместная игра с друзьями.**

[Сайт проекта](https://nessoro.github.io/TechQuest-Modpack/) · [Установка](MODPACK_README_RU.md) · [Релизы](https://github.com/Nessoro/TechQuest-Modpack/releases) · [Каталог модов](https://nessoro.github.io/TechQuest-Modpack/#mods) · [Ошибки и предложения](https://github.com/Nessoro/TechQuest-Modpack/issues)

| Параметр | Значение |
| --- | --- |
| Minecraft Java | 1.21.1 |
| NeoForge | 21.1.264 |
| Java | 21 |
| Профиль | Единый Optimized |
| Версия в `main` на 02.12.2026 | 0.3.3.29 — кандидат, не стабильный релиз |

## Что входит в сборку

- Промышленность: BuildCraft Community Edition, IC2: Nostalgia, Create, Mekanism, Modern Industrialization, Applied Energistics 2.
- Приключения: новые структуры, измерения, магия, мобы и боссы.
- Военная техника: Superb Warfare и Incoming.
- Удобство и оптимизация: карты Xaero, JEI, Jade, русский путеводитель Patchouli, оптимизации клиента и диагностика Spark.

Точный состав, версии и стороны установки определяет [modlist.json](modlist.json), а не описание на сайте или исторические документы.

## Как начать играть

1. Для Windows 10/11 используйте графический установщик `TechQuest_<версия>.exe`. Python и сторонний лаунчер игроку не нужны.
2. Установите Java 21 и NeoForge 21.1.264; выберите отдельную папку TechQuest в установщике и официальном Minecraft Launcher.
3. Начните с нового мира. Перед обновлением сделайте резервную копию существующего профиля и мира.

Для тестирования кандидата 0.3.3.29 используйте только соответствующий успешный запуск [Build TechQuest alpha](https://github.com/Nessoro/TechQuest-Modpack/actions/workflows/build-alpha.yml), сверяя версию, исходный коммит, BUILD_IDENTITY.json и отчёт безопасности. Наличие артефакта не означает стабильный выпуск.

[Подробное руководство: Windows, .mrpack, сервер и обновления](MODPACK_README_RU.md).

## Открытые вопросы перед стабильным выпуском

| Приоритет | Вопрос | Что нужно подтвердить |
| --- | --- | --- |
| Высокий | DragonRise 1.5.1 | В 0.3.3.29 — необязательный ручной импорт. Кандидат 0.3.3.30 ([#89](https://github.com/Nessoro/TechQuest-Modpack/pull/89)) делает мод обязательным; нужен одобренный публичный источник и подтверждение разрешения. |
| Высокий | IC2: Nostalgia | Закреплённый JAR является обязательным; проверить права на его распространение. |
| Высокий | Совместимость и сохранность мира | Проверить взаимодействие Superb Warfare, Incoming, Burnt и Explosion Overhaul; измерить FPS/TPS, проверить мир после разрушений и работу защиты территорий. |
| Средний | Physics Mod Lite | Подтвердить пользу визуальных эффектов и приемлемую нагрузку на клиент. |
| Средний | Производительность | В манифесте клиентская прорисовка 16, симуляция 5, лимит 60 FPS; серверная дальность 14 указана в профиле. Нужны реальные замеры, а не только успешная сборка. |

Эти пункты не являются решением об удалении модов. Статус принятия кандидатов и доказательства проверок ведутся в [PR #82](https://github.com/Nessoro/TechQuest-Modpack/pull/82) и журнале разработки. Сборка, хеши и тест запуска до меню не заменяют полноценную игру на сервере.

## Разработка

```sh
python build_pack.py --resolve-only
python build_pack.py
python -m unittest discover -s tests -v
python scripts/sync_site_mods.py
```

| Документ | Назначение |
| --- | --- |
| [CONTRIBUTING.md](CONTRIBUTING.md) / [AGENTS.md](AGENTS.md) | Правила работы и проверки изменений |
| [Журнал разработки](docs/TECHQUEST_033_DEVELOPMENT_JOURNAL_RU.md) | Решения, версии и история патчей |
| [Технические задания](docs/technical-specs/) | Спецификации для Codex |
| [QA](QA_0.3.3_RU.md) / [Аудит PR #82](https://github.com/Nessoro/TechQuest-Modpack/pull/82) | Область и свидетельства испытаний |
| [Воспроизводимые сборки](docs/REPRODUCIBLE_BUILDS_RU.md) / [Безопасные обновления](docs/SECURE_UPDATES_RU.md) | Версии, целостность и выпуск |
| [Публикация и сайт](ПУБЛИКАЦИЯ_И_САЙТ.md) | GitHub Pages и публикация |

Ранее описанные микропатчи и эксперименты остаются в журнале, профильных документах и [исторической версии README](https://github.com/Nessoro/TechQuest-Modpack/blob/147f50fdd2f7f9b8ed26e3b91c421de10abb6bfe/README.md). Исторические ветки не являются отдельными актуальными редакциями.

TechQuest не связан с Mojang/Microsoft. Права на сторонние моды принадлежат их авторам; условия распространения проверяются отдельно. Собственный код — по [LICENSE](LICENSE).

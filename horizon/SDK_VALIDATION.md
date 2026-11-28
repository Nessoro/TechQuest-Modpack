# Официальная проверка Horizon SDK

Workflow проверяет собственный блок TechQuest с помощью `cargo-horizon-mod`.
Закреплена ревизия Horizon `c78187dffffb60f31517eadcb87413386e8ce729` и Rust 1.99.1.
Расположение проверенного источника, Git tree и контрольные суммы указаны в
[файле пинов сборки](source/upstream-build-sources.json).

1. GitHub Actions получает закреплённые исходники и проверяет коммит, Git tree,
   `Cargo.lock` и лицензию перед сборкой SDK.
2. В каталоге first_party/expedition_marker выполняется официальный build.
3. Выполняется официальный check --json и публикуется артефакт с результатом.
4. При ошибке workflow не объявляет мод проверенным; нужно исправить код под реальный API.

[Workflow GitHub Actions](https://github.com/Nessoro/TechQuest-Modpack/actions/workflows/horizon-sdk-check.yml) · [Успешная проверка после восстановления источника](https://github.com/Nessoro/TechQuest-Modpack/actions/runs/46154940903) · [Офлайн-восстановление](UPSTREAM_RECOVERY.md)

Это подтверждает только совместимость структуры контент-мода с SDK и проверками реестра. Это не тест реальной игры Horizon 26.3, не запуск многопользовательского сервера и не доказательство переноса сторонних Java-механик. Для этого нужны отдельные runtime-проверки и лицензии на сторонние ресурсы.

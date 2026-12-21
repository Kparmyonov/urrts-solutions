# Решения заданий по УРРТС

Практикум (`code/`) и домашнее задание (`hw/`) по курсу «Управление распределёнными робототехническими системами» (МГТУ им. Н. Э. Баумана, СМ7, 2026). Окружение — Docker-образ с ROS 2 Jazzy, Nav2 и Webots R2025a (`docker/`).

```
urrts-solutions/
├── code/      практикум ПР1–ПР6 (копия 05_Практикум/code)
├── hw/        домашнее задание (копия 06_ДЗ/code, рабочее пространство ROS 2)
├── docker/    Dockerfile, compose.yaml и добавки compose.*.yaml (WSLg, NVIDIA, Linux)
├── scripts/   проверки окружения, тестов и требований сдачи
├── reports/   отчёты бригады
└── .github/   CI: pr.yml (Pull Request), submit.yml (теги сдачи)
```

[Домашнее задание, вариант 7](#домашнее-задание-вариант-7)

## 1. Настройка и запуск

Проверено на Windows 11 + WSL2 (Ubuntu 24.04) + Docker Desktop + NVIDIA.

**Один раз:**

1. `C:\Users\<имя>\.wslconfig`, затем `wsl --shutdown` в PowerShell:

   ```ini
   [wsl2]
   memory=12GB
   swap=8GB
   ```
2. Docker Desktop → Settings → Resources → WSL integration → включить Ubuntu.
3. Клонировать в файловую систему Ubuntu (не в `/mnt/c`) и собрать образ:

   ```bash
   git clone https://github.com/Kparmyonov/urrts-solutions.git ~/urrts-solutions
   cd ~/urrts-solutions
   scripts/setup_docker.sh
   cd docker && docker compose build
   ```

   `scripts/setup_docker.sh` запускается на хосте один раз на каждой машине. Он определяет, WSL это или родной Linux и есть ли NVIDIA, и записывает `docker/.env` (в git не попадает): список нужных `compose.*.yaml`, `HOST_UID` и `HOST_GID`. Дальше команды везде одинаковые, без флагов `-f`. На другой машине (другой uid, нет видеокарты) просто запустите скрипт заново.
4. Проверить окружение (раздел 3).

**Каждый раз:**

```bash
cd ~/urrts-solutions/docker
docker compose run --rm urrts
```

Код правим на хосте (`code ~/urrts-solutions`), запускаем в контейнере. Первый запуск Webots скачивает модели роботов (несколько минут). Они сохраняются в томе `webots-cache`.

## 2. Работа в бригаде

**Изменения — только через ветку и Pull Request.** `main` защищён: прямой push запрещён, слияние возможно только при зелёных проверках `practicum`, `homework`, `style`.

```bash
git switch main && git pull
git switch -c <имя>/<задача>
git add <файлы> && git commit -m "<задача: что изменилось>"
git push -u origin <имя>/<задача>
gh pr create --base main --fill
```

Договорённости:

- сообщения коммитов — на английском;
- PR сливаем через **Squash and merge**: один PR — один коммит в `main`;
- файлы `tests/` не меняем: это условие сдачи, CI сверяет их с выданными;
- коммитим код, `code/reports/`, `code/webots/worlds/*.wbt` (`run.py` перезаписывает миры под зерно 7 - номер бригады) и отчёты. Не коммитим `build/`, `install/`, `log/` и видео. Единственное исключение для видео — обязательная [запись домашнего задания](reports/hw/video/webots-2026-12-18.webm), уже добавленная в Git.

**Сдача работы** — тег на `main` после слияния PR:

```bash
git switch main && git pull
git tag pr1 && git push origin pr1
gh run watch
```

Тег сдаётся преподавателю, только если `Submission check` зелёный. Если упал: исправить через PR, затем удалить тег и поставить заново (раздел 4).

## 3. Проверки

**Один раз после настройки** — окружение работает (в контейнере):

```bash
scripts/check_env.sh
```

**Остальное делает GitHub Actions:**

| Когда | Workflow | Что проверяет |
|---|---|---|
| каждый Pull Request в `main` | `PR checks` | тесты преподавателя не изменены; тесты практикума и ядер ДЗ (недописанные шаги допустимы, сломанные — нет); ruff; чистота репозитория |
| push тега `pr1`…`pr6`, `hw1`…`hw4` | `Submission check` | требования сдачи для тега: тесты проходят, результаты и журналы Webots закоммичены, числа воспроизводятся с seed 7 |

Статусы в выводе: `OK`, `TODO` — шаг ещё не написан, `PART` — в работе, `WARN` — замечание, `FAIL` — исправить. Пайплайн падает только на `FAIL`.

Те же проверки можно запустить локально в контейнере: `scripts/check_tests.sh [pr|hw]` и `scripts/check_requirements.sh [--fast] [тег]`.

## 4. Полезные команды

**Docker** (из `~/urrts-solutions/docker`):

| Команда | Зачем |
|---|---|
| `docker compose config` | показать итоговую конфигурацию (какие файлы и переменные подключены) |
| `docker compose run --rm urrts` | войти в контейнер |
| `docker compose run --rm urrts <команда>` | выполнить одну команду и выйти, например `scripts/check_env.sh` |
| `docker compose build` | пересобрать образ после правки Dockerfile |
| `docker volume rm docker_webots-cache docker_webots-config` | сбросить кэш и настройки Webots |

**Практикум** (в контейнере, `~/ws/code`):

| Команда | Зачем |
|---|---|
| `python3 -m unittest tests.test_pr1 -v` | все тесты работы |
| `python3 -m unittest tests.test_pr1.Step2Consensus -v` | тесты одного шага |
| `python3 experiments/pr1.py --seed 7` | эксперименты → `code/reports/пр1/` |
| `python3 webots/run.py run pr1_formation --seed 7` | прогон Webots без окна → `code/reports/webots/` |
| `python3 webots/run.py show pr1_formation --seed 7` | открыть сцену в окне |

**ДЗ** (в контейнере, `~/ws/hw/urrts_ws`):

| Команда | Зачем |
|---|---|
| `colcon build --symlink-install && source install/setup.bash` | собрать рабочее пространство |
| `python3 -m pytest src/urrts_fleet/test -q` | тесты ядер |

**Стиль** (на хосте, из корня репозитория):

| Команда | Зачем |
|---|---|
| `docker run --rm -v "$PWD":/io -w /io ghcr.io/astral-sh/ruff check code hw` | ruff, как в CI |

**GitHub** (на хосте):

| Команда | Зачем |
|---|---|
| `gh pr create --base main --fill` | создать PR из текущей ветки |
| `gh pr checks --watch` | следить за проверками PR |
| `gh pr merge --squash --delete-branch` | слить PR и удалить ветку |
| `gh run watch` | следить за последним запуском (например, после тега) |
| `gh run view --log-failed` | лог упавших шагов |
| `gh run view <ID> --log \| grep -A40 "Show"` | полный лог шага, включая успешные |
| `git tag -d pr1 && git push origin --delete pr1` | удалить тег локально и на GitHub |

## 5. Типовые ошибки

| Симптом | Решение |
|---|---|
| `docker: command not found` в Ubuntu | включить WSL integration (раздел 1, п. 2), открыть терминал заново |
| `unable to open display :0` | контейнер запущен не через `docker compose`, или не смонтированы `/tmp/.X11-unix` и `/mnt/wslg` |
| `glxinfo` в контейнере показывает `llvmpipe` | без NVIDIA это нормально. С NVIDIA: `scripts/setup_docker.sh` на хосте, в `docker/.env` должен быть `compose.nvidia-wsl.yaml` |
| Webots: «GPU vendor is Microsoft Corporation», эффекты выключены | ложная тревога (так называется драйвер d3d12); вернуть тени в Tools → Preferences → OpenGL |
| Webots: `Cannot download ... header compression context` / `Connection closed` | GitHub рвёт параллельные загрузки; закрыть Webots и запустить снова, докачает |
| Окно Webots медленное (< 1.0x) | так работает WSLg; выключить тени и ambient occlusion, уменьшить окно. На `run.py run` не влияет |
| Огромный курсор в Webots | `XCURSOR_SIZE` в `docker/compose.yaml` под свой экран |
| Файлы из контейнера принадлежат root | образ собран не с вашим uid — `scripts/setup_docker.sh`, затем `docker compose build --no-cache` |
| `~/.cache` или `~/.config` в контейнере принадлежат root | тома созданы старым образом — удалить тома (раздел 4) |
| `CRLF will be replaced by LF` при `git add` | редактор сохраняет с окончаниями Windows; VS Code → Files: Eol = `\n` |
| `/bin/bash^M: bad interpreter` | файл с CRLF: `sed -i 's/\r$//' <файл>` |
| `push declined due to repository rule violations` | push в `main` запрещён — работать через ветку и PR |
| `gh auth login`: `slow_down` | `gh` из репозитория Ubuntu (2.45) устарел — поставить официальный (cli.github.com) |
| `nvidia ... prestart hook` / `no adapters were found` при запуске | в `docker/.env` подключён `compose.nvidia-wsl.yaml`, а видеокарты нет — `scripts/setup_docker.sh` заново |
| `unable to open display`, нет `docker/.env` | не запускался `scripts/setup_docker.sh` |
| Тест или прогон падает с `NotImplementedError` | шаг ещё не написан, это нормально |

## Домашнее задание, вариант 7

Роботы на складе распределяют заказы без центрального диспетчера, забирают грузы и доставляют их на станции. Одни и те же узлы ROS 2 управляют флотом в Sim2D и Webots.

1. **Архитектура и модель.** Описали склад, радиосвязь между роботами, поток заказов и метрики.
2. **Распределение заказов.** Реализовали распределённый аукцион CBBA и автомат исполнителя от выбора заказа до разгрузки.
3. **Движение и отказы.** Добавили резервирование клеток и возврат заказов при потере связи с роботом.
4. **Webots и Nav2.** Подключили навигацию и сравнили движение и доставку в двух симуляторах.

**Потери радиопакетов.** В разделе 6 отчёта сравниваются шесть уровней потерь от 0 до 50 % на зёрнах 7–9. Измеряли время закрепления, дубли и производительность. В отдельной серии с записью rosbag при 0 и 50 % потерь общее решение наблюдали для 16 и 12 из 18 начальных заказов соответственно. Повторное измерение по другой методике приведено в разделе 9.8.

**Дополнительные задания.** ★1 — разрешение споров за заказ до погрузки, включая отмену уже принятого задания у проигравшего робота. ★5 — распределение заказов с учётом разных скоростей роботов.

### Проверка ★1 и Р4 после доработки

При включённом `claim_guard` роботы предварительно согласуют заявки и передают по радио сведения о текущем закреплении. После двойного назначения приоритет у робота с грузом, до погрузки выигрывает более раннее закрепление, при равенстве — меньший идентификатор. Уступка `yielded` отменяет действие и освобождает исполнителя. Она не создаёт новую версию. Если груз уже у обоих, каждый сообщает `both_loaded` один раз и продолжает рейс. В этом случае возможна повторная доставка.

В [контрольном опыте](reports/hw/verification/double_7/events.ndjson) два робота приняли o001. r2 уступил и взял o003, r1 один раз доставил o001. В [метриках](reports/hw/verification/double_7/result.json) сохранён дубль (`duplicates=1`), отдельно учтены предварительные уступки (`prevented=0`) и отмены после закрепления (`resolved=1`).

В [повторе стрессового опыта](reports/hw/verification/stress/summary.csv) без защиты зарегистрировано 53 дубля, с защитой — 0. На стадии заявок зарегистрировано 45 уступок.

В [целевом тесте Р4](reports/hw/verification/r4.csv) r2 остановлен на 2,20 с с двумя незакреплёнными выигрышами на каждом зерне. Максимальное время до новой ставки у трёх оставшихся роботов составило 1,20, 1,20 и 3,25 с на зёрнах 7, 8 и 9. Все 18 наблюдений уложились в 6 с.

### Архивная серия final20

[Отчёт Markdown](reports/hw/report.md) · [Отчёт PDF](reports/hw/report_hw7.pdf) · [Протокол final20](reports/hw/final20/README.md) · [Запись Webots от 18 декабря](reports/hw/video/webots-2026-12-18.webm)

Запись и сравнение в разделе 7 относятся к более ранним версиям. Итоговые данные от 20 декабря 2026 года приведены в конце раздела 9.9 и в пункте 11 выводов. В каждом режиме выполнено три запуска по 600 с. В Sim2D работали четыре робота со скоростью 0,3 м/с, в Webots — три со скоростью 0,2 м/с. Потоки заказов различались.

| Режим | Доставки в Sim2D | Доставки в Webots |
| --- | ---: | ---: |
| Штатный | 66 | 34 |
| Остановка r2 на 300-й секунде | 56 | 22 |

В штатных опытах конфликтов не зарегистрировано. При отказе счётчики зафиксировали 26 конфликтов в Sim2D и 3 сближения в Webots. В этих 12 запусках до доработки ★1 не было подходящих наблюдений для проверки срока сброса ставки по Р4.

### Сверка сохранённых результатов

Из корня репозитория с Python 3 и PyYAML выполните `bash hw/replay_final20.sh`. Скрипт распакует архивы во временный каталог, сверит исходные данные и пересчитает таблицы без запуска симуляторов.

### Сборка и запуск итоговой конфигурации

Сначала подготовьте образ `urrts:dev` по разделу 1. Для сценариев ниже использовались Ubuntu 24.04, Docker Compose, X11, xauth и NVIDIA. Оба сценария используют [конфигурацию NVIDIA Compose](docker/compose.nvidia-linux.yaml) из проекта. Нужны NVIDIA Container Toolkit и действующая графическая сессия. Скрипты создают временный файл авторизации X11 через xauth и удаляют его при выходе. При необходимости путь к другой конфигурации задаётся через `NVIDIA_COMPOSE`.

Команды выполняются на хосте из корня проекта в одной оболочке. Сборка использует копию исходников и включает тесты. Готовые конфигурации находятся в [hw/final_configs](hw/final_configs/). Сохраняйте новые результаты отдельно от исходной серии.

```bash
lab="$(mktemp -d)/workspace"
export FINAL20_OUT="$(mktemp -d "$PWD/reports/hw/final20/recheck.XXXXXXXX")"
bash hw/final20.sh "$lab" build
bash hw/final20.sh "$lab" sim_7
bash hw/final20.sh "$lab" web_7
```

Полная последовательность для всех 12 запусков, включая отказы, приведена в [протоколе](reports/hw/final20/README.md).

### Повтор целевых проверок

После сборки с переменной `lab` из предыдущего примера запустите в отдельном каталоге результатов следующие команды. В режиме `double_7` стенд принудительно вызывает штатное закрепление на двух роботах. В остальных режимах вмешательства в назначение нет.

```bash
export FINAL20_OUT="$(mktemp -d)"
bash hw/final20.sh "$lab" r4_7 r4_8 r4_9 double_7
python3 hw/check_verification.py "$FINAL20_OUT"
bash hw/recheck_star1.sh "$lab"
```

Сохранённые измерения можно проверить командой `python3 hw/check_verification.py reports/hw/verification`. Стрессовый сценарий запускает шесть независимых симуляций параллельно в разных доменах ROS.

### Демонстрация Webots

На хосте из корня проекта выполните `bash hw/demo.sh`. Скрипт отдельно соберёт проект и откроет Webots с графическим интерфейсом. Сценарий длится 180 с, зерно 7, остановка r2 на 75-й секунде. Путь к журналам появится в терминале.

### Модульные тесты

В контейнере из раздела 1 выполните следующие команды.

```bash
source /opt/ros/jazzy/setup.bash
cd ~/ws/hw/urrts_ws
colcon build --symlink-install
source install/setup.bash
python3 -m pytest -q src/urrts_fleet/test
```

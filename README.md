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
- коммитим код, `code/reports/`, `code/webots/worlds/*.wbt` (`run.py` перезаписывает миры под зерно 7 - номер бригады) и отчёты. Не коммитим `build/`, `install/`, `log/` и видео — это уже в `.gitignore`.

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

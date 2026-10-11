#!/bin/bash
# Требования курса к сдаче — проверяются на тегах, как их будет проверять преподаватель:
#   pr1…pr6 — практикум, hw1…hw4 — этапы ДЗ. Несуществующий тег = работа ещё не сдана (TODO).
# Для каждого тега код извлекается во временную папку (git worktree), рабочая копия не трогается.
#
#   scripts/check_requirements.sh            — все теги, включая перезапуск экспериментов
#   scripts/check_requirements.sh --fast     — без перезапуска экспериментов
#   scripts/check_requirements.sh pr2        — только один тег (так его вызывает CI на push тега)
#   SEED=17 — зерно (номер бригады), по умолчанию 17
set -u
source "$(dirname "$0")/lib.sh"
FAST=0; ONLY=""
for a in "$@"; do
  case "$a" in
    --fast) FAST=1 ;;
    pr[1-6]|hw[1-4]) ONLY="$a" ;;
    *) echo "неизвестный аргумент: $a (ожидается --fast или тег pr1…pr6, hw1…hw4)"; exit 2 ;;
  esac
done
cd "$ROOT" || exit 1
command -v git >/dev/null || { echo "нужен git (добавьте его в Dockerfile)"; exit 1; }
LOG="$(mktemp -d /tmp/urrts_req.XXXX)"
WT="$LOG/worktree"
cleanup() { git worktree remove --force "$WT" >/dev/null 2>&1; }
trap cleanup EXIT

# сценарии Webots, журналы которых сдаются с работой
declare -A WEBOTS=([1]="pr1_formation pr1_formation_fail" [4]="pr4_warehouse"
                   [5]="pr5_coverage" [6]="pr6_swap pr6_swap_mute")
# задания со звёздочкой, тесты которых в базовом маршруте могут не проходить
declare -A STAR=([1]="Step5WMSR" [5]="Step5CI")

checkout() { cleanup; git worktree add --detach "$WT" "$1" >/dev/null 2>&1; }
at_tag()  { git cat-file -e "$1:$2" 2>/dev/null; }      # есть ли файл/папка в теге

section "Репозиторий"
for p in code/reports/x reports/x; do
  if git check-ignore -q "$p"; then fail "$(dirname $p)/ скрыт в .gitignore — результаты обязаны коммититься"
  else ok "$(dirname $p)/ не скрыт в .gitignore"; fi
done
if [ -n "$(git status --porcelain -- code/tests hw/urrts_ws/src/urrts_fleet/test)" ]; then
  fail "есть незакоммиченные изменения в файлах тестов"
else
  ok "файлы тестов без локальных изменений"
fi

has_tag() { git rev-parse -q --verify "refs/tags/$1" >/dev/null; }
if [ -n "$ONLY" ] && ! has_tag "$ONLY"; then fail "тега $ONLY нет"; summary; exit 1; fi

for N in 1 2 3 4 5 6; do
  tag="pr$N"
  [ -n "$ONLY" ] && [ "$ONLY" != "$tag" ] && continue
  section "ПР$N (тег $tag)"
  if ! has_tag "$tag"; then todo "тега нет — работа не сдана"; continue; fi
  ok "тег на коммите $(git rev-parse --short "$tag^{commit}")"

  # 1. тесты на теге не изменены
  want=$(grep " code/tests/test_pr$N.py$" scripts/tests.sha256 | cut -d' ' -f1)
  have=$(git show "$tag:code/tests/test_pr$N.py" | sha256sum | cut -d' ' -f1)
  [ "$want" = "$have" ] && ok "test_pr$N.py совпадает с выданным" || fail "test_pr$N.py на теге изменён — блокирующее условие"

  checkout "$tag" || { fail "не удалось извлечь тег"; continue; }

  # 2. тесты проходят на теге (кроме классов заданий со звёздочкой)
  out="$LOG/test_pr$N.txt"
  (cd "$WT/code" && python3 -m unittest "tests.test_pr$N" >"$out" 2>&1); rc=$?
  if [ $rc -eq 0 ]; then
    ok "python -m unittest tests.test_pr$N — проходит"
  else
    failed=$(grep -oE '^(ERROR|FAIL): .*\(tests\.test_pr[0-9]\.[A-Za-z0-9]+' "$out" | sed 's/.*\.//' | sort -u)
    star="${STAR[$N]:-}"
    if [ -n "$star" ] && [ "$(echo "$failed" | grep -vx "$star")" = "" ]; then
      warn "базовый маршрут проходит; $star (★) не выполнено"
    else
      fail "тесты не проходят: $(echo $failed) (см. $out)"
    fi
  fi

  # 3. результаты экспериментов закоммичены
  rdir=""
  for d in "code/reports/пр$N" "code/reports/pr$N"; do at_tag "$tag" "$d" && rdir="$d"; done
  if [ -z "$rdir" ]; then fail "нет результатов экспериментов (code/reports/пр$N)"
  else ok "результаты: $rdir ($(git ls-tree -r --name-only "$tag" -- "$rdir" | wc -l) файлов)"; fi

  # 4. журналы Webots
  for sc in ${WEBOTS[$N]:-}; do
    at_tag "$tag" "code/reports/webots/$sc.json" && ok "журнал Webots $sc" || fail "нет code/reports/webots/$sc.json"
  done

  # 5. эксперимент варианта
  at_tag "$tag" "code/experiments/pr${N}_variant.py" && ok "эксперимент варианта pr${N}_variant.py" \
    || warn "нет code/experiments/pr${N}_variant.py (исследовательский вопрос варианта)"

  # 6. числа воспроизводятся кодом с тега
  #    (csv пишет \r\n, а .gitattributes хранит \n — окончания строк при сравнении игнорируем)
  if [ $FAST -eq 1 ] || [ -z "$rdir" ]; then
    [ $FAST -eq 1 ] && todo "воспроизводимость не проверялась (--fast)"
  else
    regen="$LOG/regen_pr$N"
    if (cd "$WT/code" && python3 "experiments/pr$N.py" --seed "$SEED" --out "$regen" >"$LOG/exp_pr$N.txt" 2>&1); then
      bad=0; cnt=0
      for f in "$regen"/*.csv; do
        [ -e "$f" ] || continue
        cnt=$((cnt+1)); name=$(basename "$f")
        if ! git show "$tag:$rdir/$name" 2>/dev/null | diff -q --strip-trailing-cr - "$f" >/dev/null; then
          fail "числа не воспроизводятся: $rdir/$name (seed $SEED)"; bad=1
        fi
      done
      [ $bad -eq 0 ] && ok "таблицы экспериментов воспроизводятся с seed $SEED: $cnt из $cnt"
    else
      fail "experiments/pr$N.py падает на теге (см. $LOG/exp_pr$N.txt)"
    fi
  fi
done

case "$ONLY" in pr*) echo; echo "Подробный вывод: $LOG"; summary; exit $? ;; esac
HW_TAGS="hw1 hw2 hw3 hw4"; [ -n "$ONLY" ] && HW_TAGS="$ONLY"
section "ДЗ (теги ${HW_TAGS// /, })"
last=""
for tag in $HW_TAGS; do
  if has_tag "$tag"; then ok "тег $tag"; last="$tag"; else todo "тега $tag нет"; fi
done
for tag in $HW_TAGS; do
  case "$tag" in hw3|hw4) ;; *) continue ;; esac     # тесты ядер обязаны проходить с этапа 3
  has_tag "$tag" || continue
  for f in $(grep ' hw/urrts_ws/src/urrts_fleet/test/' scripts/tests.sha256 | cut -d' ' -f3); do
    want=$(grep " $f$" scripts/tests.sha256 | cut -d' ' -f1)
    [ "$(git show "$tag:$f" | sha256sum | cut -d' ' -f1)" = "$want" ] || fail "$tag: $f изменён"
  done
  checkout "$tag" || { fail "не удалось извлечь $tag"; continue; }
  source_ros
  out="$LOG/pytest_$tag.txt"
  if (cd "$WT/hw/urrts_ws" && colcon build >"$LOG/colcon_$tag.txt" 2>&1 \
      && set +u && source install/setup.bash && python3 -m pytest -q src/urrts_fleet/test >"$out" 2>&1); then
    ok "$tag: pytest src/urrts_fleet/test проходит"
  else
    fail "$tag: тесты ядер не проходят (см. $out)"
  fi
done
if [ -n "$last" ] && [ "$last" != hw1 ]; then
  runs=$(git ls-tree -r --name-only "$last" -- reports/hw | grep -c '/result.json$')
  if [ "$runs" -eq 0 ]; then fail "$last: нет журналов прогонов reports/hw/*/result.json"
  elif [ "$runs" -lt 3 ]; then warn "$last: прогонов $runs — нужно не меньше трёх зёрен на конфигурацию"
  else ok "$last: журналов прогонов $runs"; fi
fi

echo; echo "Подробный вывод: $LOG"
summary

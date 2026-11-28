#!/usr/bin/env bash
# Đánh giá trọn gói, chạy ở gốc repo trên macOS / Linux (bash 3.2 trở lên):
#
#   1. main      Baseline (không bộ nhớ) và hệ thống trên một bộ kịch bản, in bảng chỉ số của BTC.
#   2. ablation  Bảng 5 cột trên bộ đóng băng 19 kịch bản: Baseline, Harness, +GapLoop, +Reflection, Combined,
#                dùng hai phiên bản đã học và đã duyệt có sẵn trong repo (kiến thức v9, skill v1).
#   3. learning  Hai vòng cải tiến chạy thật từ agent gốc (Knowledge Gap Loop, rồi Reflection): đo R0 trên bộ
#                đóng băng, học trên bộ học, công bố, đo R1, so sánh từng ca, rồi quay agent về phiên bản 0.
#
#   scripts/evaluation/full.sh                       # cả ba phần, hỏi xác nhận trước khi gọi model
#   scripts/evaluation/full.sh --scenarios data/btc-test --only main
#   scripts/evaluation/full.sh --dry-run             # chỉ in các lệnh sẽ chạy, không gọi model
#
# Trước khi chạy, script tự chuẩn bị (bỏ qua bằng --no-setup): tạo .venv và cài requirements-dev.txt nếu Python chưa
# có thư viện của dự án; bật Postgres bằng `docker compose up -d postgres` và đặt DATABASE_URL nếu chưa có; kiểm tra
# có key của model. Catalog, CRM, khuyến mãi và mock tool được đọc từ gói của BTC (apps/ai-agent-service/data/btc,
# hoặc BTC_DATA_DIR) và nạp lại trước mỗi kịch bản. Mọi lần chạy đều gọi model thật (tốn phí). Kết quả và log ở
# evaluation/runs/<tên>/ (không nằm trong git); trace của phần main chép ra evaluation/runs/<tên>/trace.jsonl.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

NAME="full-$(date +%Y%m%d-%H%M%S)"
SCENARIOS=""
PARTS="main ablation learning"
REFLECTION_SET="warranty"
KB_VERSION=9
SKILLS_VERSION=1
DRY=0
YES=0
SETUP=1

usage() {
  cat <<'EOF'
Cách dùng: scripts/evaluation/full.sh [tuỳ chọn]

  --scenarios DIR       bộ kịch bản của phần main (mặc định: data/btc-test nếu có file *.json,
                        nếu không thì bộ mẫu công khai của BTC)
  --name NAME           tên lần chạy, thư mục evaluation/runs/NAME (mặc định: full-<ngày giờ>)
  --only PARTS          chỉ chạy các phần này, cách nhau bằng dấu phẩy: main,ablation,learning
  --reflection-set SET  bộ học của Reflection: warranty (mặc định), budget hoặc conduct
  --kb-version N        phiên bản kiến thức của cột GapLoop và Combined (mặc định 9)
  --skills-version N    phiên bản skill của cột Reflection và Combined (mặc định 1)
  --dry-run             chỉ in các lệnh, không chạy
  --no-setup            không tạo .venv, không bật Postgres (môi trường đã sẵn sàng)
  --yes                 không hỏi xác nhận
  -h, --help            hiện hướng dẫn này
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --scenarios) SCENARIOS="$2"; shift 2 ;;
    --name) NAME="$2"; shift 2 ;;
    --only) PARTS="$(echo "$2" | tr ',' ' ')"; shift 2 ;;
    --reflection-set) REFLECTION_SET="$2"; shift 2 ;;
    --kb-version) KB_VERSION="$2"; shift 2 ;;
    --skills-version) SKILLS_VERSION="$2"; shift 2 ;;
    --dry-run) DRY=1; shift ;;
    --no-setup) SETUP=0; shift ;;
    --yes|-y) YES=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Không hiểu tuỳ chọn: $1" >&2; usage >&2; exit 2 ;;
  esac
done

for part in $PARTS; do
  case "$part" in main|ablation|learning) ;; *) echo "--only nhận main, ablation, learning; không nhận '$part'" >&2; exit 2 ;; esac
done
want() { case " $PARTS " in *" $1 "*) return 0 ;; *) return 1 ;; esac; }

PY="${PYTHON:-}"
if [ -z "$PY" ]; then
  if [ -x apps/ai-agent-service/.venv/bin/python ]; then PY=apps/ai-agent-service/.venv/bin/python
  elif [ -x .venv/bin/python ]; then PY=.venv/bin/python
  elif command -v python >/dev/null 2>&1; then PY=python
  else PY=python3
  fi
fi
export PYTHONPATH="apps/ai-agent-service/src:packages/backend-common${PYTHONPATH:+:$PYTHONPATH}"
export PYTHONIOENCODING=utf-8

# A variable's value: the environment first, then .env (the order run_eval.py reads them in).
setting() {
  local value
  eval "value=\${$1:-}"
  if [ -z "$value" ] && [ -f .env ]; then
    value="$(grep -E "^$1=" .env | tail -n 1 | cut -d= -f2- | sed -e 's/^["'\'']//' -e 's/["'\'']$//')"
  fi
  printf '%s' "$value"
}

# ── 0. Môi trường: Python và thư viện, Postgres, key của model ──────────────────────────────────────────────────
setup() {
  if ! "$PY" -c "import langgraph, fastmcp, psycopg, dotenv" >/dev/null 2>&1; then
    local base=""
    for candidate in python3.12 python3.13 python3; do
      if command -v "$candidate" >/dev/null 2>&1; then base="$candidate"; break; fi
    done
    [ -n "$base" ] || { echo "Cần Python 3.12 để tạo .venv" >&2; exit 2; }
    echo "Python chưa có thư viện của dự án: tạo .venv bằng $base và cài requirements-dev.txt (vài phút)."
    run "$base" -m venv .venv
    run .venv/bin/pip install --disable-pip-version-check -q -r requirements-dev.txt
    PY=.venv/bin/python
  fi
  if [ -z "$(setting DATABASE_URL)" ] && [ -z "$(setting EVAL_DATABASE_URL)" ]; then
    command -v docker >/dev/null 2>&1 || { echo "Chưa có DATABASE_URL và không có Docker để bật Postgres" >&2; exit 2; }
    echo "Chưa có DATABASE_URL: bật Postgres của docker compose."
    run docker compose up -d postgres
    if [ "$DRY" = 0 ]; then
      local tries=0
      until docker compose exec -T postgres pg_isready -U postgres -d app_db >/dev/null 2>&1; do
        tries=$((tries + 1)); [ "$tries" -lt 60 ] || { echo "Postgres chưa sẵn sàng sau 60 s" >&2; exit 2; }
        sleep 1
      done
    fi
    local password; password="$(setting POSTGRES_PASSWORD)"
    export DATABASE_URL="postgresql+psycopg://postgres:${password:-local-postgres-change-me}@127.0.0.1:5432/app_db"
  fi
  if [ -z "$(setting OPENAI_API_KEY)" ] && [ -z "$(setting LLM_PROVIDER)" ] && [ -z "$(setting AGENT_PROFILE)" ]; then
    echo "Chưa có OPENAI_API_KEY (môi trường hoặc .env); hoặc đặt LLM_PROVIDER/LLM_MODEL với key tương ứng." >&2
    [ "$DRY" = 1 ] || exit 2
  fi
}

AGENT=apps/ai-agent-service
AB19=evaluation/results/20261127/scenarios/ab-19
RUNS=evaluation/runs
OUT="$RUNS/$NAME"

if [ -z "$SCENARIOS" ]; then
  if ls data/btc-test/*.json >/dev/null 2>&1; then SCENARIOS=data/btc-test
  else SCENARIOS="$AGENT/data/btc/test_set/public_sample"
  fi
fi

# Inputs, checked before anything spends money.
need() { [ -e "$1" ] || { echo "Thiếu $1" >&2; exit 2; }; }
want main && need "$SCENARIOS"
if want ablation; then
  need "$AB19"; need "$AGENT/data/kb/v$KB_VERSION.jsonl"; need "$AGENT/data/skills/v$SKILLS_VERSION.yaml"
fi
if want learning; then
  for p in data/gap-loop/learn/scenarios data/gap-loop/frozen/scenarios data/gap-loop/frozen.json data/gap-loop/answers.json \
           "data/reflection/$REFLECTION_SET/learn/scenarios" "data/reflection/$REFLECTION_SET/frozen/scenarios" \
           "data/reflection/$REFLECTION_SET/frozen.json"; do need "$p"; done
  for r in "$NAME-gap" "$NAME-reflection"; do
    [ ! -e "$RUNS/$r" ] || { echo "$RUNS/$r đã có; đặt --name khác" >&2; exit 2; }
  done
fi
[ ! -e "$OUT" ] || [ "$DRY" = 1 ] || { echo "$OUT đã có; đặt --name khác" >&2; exit 2; }

run() {
  printf '\n$'; printf ' %q' "$@"; printf '\n'
  [ "$DRY" = 1 ] || "$@"
}
section() { printf '\n==================== %s ====================\n' "$1"; }

echo "Lần chạy: $NAME   Python: $PY"
echo "Phần sẽ chạy: $PARTS"
want main && echo "  main      : $SCENARIOS ($(ls "$SCENARIOS"/*.json 2>/dev/null | wc -l | tr -d ' ') kịch bản), full + baseline"
want ablation && echo "  ablation  : $AB19 (19 kịch bản) x 5 cột, kiến thức v$KB_VERSION, skill v$SKILLS_VERSION"
want learning && echo "  learning  : vòng Knowledge Gap Loop (data/gap-loop) và vòng Reflection (data/reflection/$REFLECTION_SET)"
echo "Mọi phần đều gọi model thật và tốn phí."

if [ "$DRY" = 0 ] && [ "$YES" = 0 ]; then
  printf 'Tiếp tục? [y/N] '
  read -r answer
  case "$answer" in y|Y|yes|có|co) ;; *) echo "Đã huỷ."; exit 0 ;; esac
fi

if [ "$DRY" = 0 ]; then
  mkdir -p "$OUT"
  exec > >(tee -a "$OUT/full.log") 2>&1
fi

if [ "$SETUP" = 1 ]; then
  section "0. setup"
  setup
  echo "Python: $PY   Postgres: $([ -n "$(setting EVAL_DATABASE_URL)" ] && echo EVAL_DATABASE_URL || echo DATABASE_URL)"
fi

# ── 1. Baseline và hệ thống trên bộ kịch bản được chỉ định ───────────────────────────────────────────────────────
if want main; then
  section "1. main: $SCENARIOS"
  run "$PY" run_eval.py --scenarios "$SCENARIOS" --out "$OUT/main"
  # The trace in the organisers' format (schemas/trace_log.schema.json), one file per configuration.
  run cp "$OUT/main/full.jsonl" "$OUT/trace.jsonl"
  run cp "$OUT/main/baseline.jsonl" "$OUT/trace_baseline.jsonl"
fi

# ── 2. Bảng 5 cột trên bộ đóng băng 19 kịch bản ─────────────────────────────────────────────────────────────────────
if want ablation; then
  section "2. ablation: $AB19"
  # Cột Harness chạy kèm baseline của nó; ba cột còn lại chỉ chạy full và dùng chung cột Baseline đó.
  run "$PY" run_eval.py --scenarios "$AB19" --out "$OUT/ab19-router" --profile router
  run "$PY" run_eval.py --scenarios "$AB19" --out "$OUT/ab19-gaploop" --no-baseline --profile gaploop --kb-version "$KB_VERSION"
  run "$PY" run_eval.py --scenarios "$AB19" --out "$OUT/ab19-reflection" --no-baseline --profile reflection --skills-version "$SKILLS_VERSION"
  run "$PY" run_eval.py --scenarios "$AB19" --out "$OUT/ab19-combined" --no-baseline --profile combined \
    --kb-version "$KB_VERSION" --skills-version "$SKILLS_VERSION"
  run "$PY" run_eval.py --report agent --run router="$OUT/ab19-router" --run gaploop="$OUT/ab19-gaploop" \
    --run reflection="$OUT/ab19-reflection" --run combined="$OUT/ab19-combined" --out "$OUT/ablation-table.md"
fi

# ── 3. Hai vòng cải tiến từ agent gốc ───────────────────────────────────────────────────────────────────────────────
# `improve round` chỉ bắt đầu khi kiến thức và skill ở phiên bản 0, và khi xong thì chuyển mọi phiên bản khác 0 của
# data/kb và data/skills sang thư mục của vòng. Các phiên bản đã duyệt có trong repo (v9, v1) vì vậy được cất tạm
# trước và luôn được trả lại khi script kết thúc, kể cả khi một vòng lỗi giữa chừng.
STASH=""
restore() {
  [ -n "$STASH" ] || return 0
  local leftover="$OUT/learning-leftover" f
  for f in "$AGENT"/data/kb/v*.jsonl; do
    [ -e "$f" ] || continue
    case "$(basename "$f")" in v0.jsonl) continue ;; esac
    [ -e "$STASH/kb/$(basename "$f")" ] && continue
    mkdir -p "$leftover/kb"; mv "$f" "$leftover/kb/"
  done
  if [ -d "$AGENT/data/skills" ] && [ -n "$(ls -A "$AGENT/data/skills" 2>/dev/null)" ]; then
    mkdir -p "$leftover"; mv "$AGENT/data/skills" "$leftover/skills"
  fi
  mkdir -p "$AGENT/data/skills"
  cp -p "$STASH"/kb/*.jsonl "$AGENT/data/kb/" 2>/dev/null || true
  cp -Rp "$STASH"/skills/. "$AGENT/data/skills/" 2>/dev/null || true
  cp -p "$STASH/knowledge.yaml" "$AGENT/config/knowledge.yaml"
  [ ! -d "$leftover" ] || echo "Một vòng dừng giữa chừng; phiên bản nó để lại đã chuyển sang $leftover"
  echo "Đã trả lại kiến thức và skill của repo (data/kb, data/skills, config/knowledge.yaml)."
  STASH=""
}

if want learning; then
  section "3. learning: Knowledge Gap Loop, Reflection ($REFLECTION_SET)"
  if [ "$DRY" = 0 ]; then
    STASH="$OUT/stash"
    mkdir -p "$STASH/kb" "$STASH/skills"
    cp -p "$AGENT/config/knowledge.yaml" "$STASH/knowledge.yaml"
    trap restore EXIT
    for f in "$AGENT"/data/kb/v*.jsonl; do
      case "$(basename "$f")" in v0.jsonl) ;; *) mv "$f" "$STASH/kb/" ;; esac
    done
    if [ -d "$AGENT/data/skills" ]; then
      cp -Rp "$AGENT/data/skills/." "$STASH/skills/"
      rm -rf "$AGENT/data/skills"
    fi
  fi
  run "$PY" -m ai_agent_service.pipeline.improve round --name "$NAME-gap" \
    --learn data/gap-loop/learn/scenarios --frozen data/gap-loop/frozen/scenarios \
    --frozen-ids data/gap-loop/frozen.json --answers data/gap-loop/answers.json --scripted
  run "$PY" -m ai_agent_service.pipeline.improve round --name "$NAME-reflection" \
    --learn "data/reflection/$REFLECTION_SET/learn/scenarios" --frozen "data/reflection/$REFLECTION_SET/frozen/scenarios" \
    --frozen-ids "data/reflection/$REFLECTION_SET/frozen.json" --scripted
  restore
  trap - EXIT
fi

section "Xong"
want main && echo "main      : $OUT/trace.jsonl (hệ thống), $OUT/trace_baseline.jsonl (baseline), bảng chỉ số in ở trên và trong $OUT/main/report.json"
want ablation && echo "ablation  : $OUT/ablation-table.md"
want learning && echo "learning  : $RUNS/$NAME-gap, $RUNS/$NAME-reflection (so sánh R0/R1 in ở trên; phần đã học trong learned/)"
[ "$DRY" = 1 ] || echo "log       : $OUT/full.log"

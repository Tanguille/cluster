#!/usr/bin/env bash
# Run one runner stage of one arm under a clean environment: run-arm.sh <arm> <stage>
# Judge retries back off 2, 4, 8, 16, then 30 s: 8 retries span ~150 s, past a ~1 min radiance restart.
set -euo pipefail
BENCH=$(cd "$(dirname "$0")/../.." && pwd)
set -a
# shellcheck source=/dev/null
. "$BENCH/env"
set +a
limits=()
[[ -n ${DOLPHINBENCH_LIMIT_SESSIONS:-} ]] && limits+=("DOLPHINBENCH_LIMIT_SESSIONS=$DOLPHINBENCH_LIMIT_SESSIONS")
[[ -n ${DOLPHINBENCH_LIMIT_TESTS:-} ]] && limits+=("DOLPHINBENCH_LIMIT_TESTS=$DOLPHINBENCH_LIMIT_TESTS")
cd "$BENCH/dolphinbench"
exec env -i HOME="$HOME" PATH=/usr/bin:/bin LANG=C.UTF-8 XDG_RUNTIME_DIR="$XDG_RUNTIME_DIR" \
    LLM_BASE_URL="$LLM_BASE_URL" LLM_API_KEY="$LLM_API_KEY" MEMINI_ADMIN_KEY="$MEMINI_ADMIN_KEY" \
    DOLPHINBENCH_PERSONAS=morgan DOLPHINBENCH_LOCAL_JUDGE=1 DOLPHINBENCH_JUDGE_BACKEND=openai \
    DOLPHINBENCH_JUDGE_MODEL=qwen-4 DOLPHINBENCH_JUDGE_KEY_ENV=LLM_API_KEY \
    DOLPHINBENCH_JUDGE_PARALLELISM=1 DOLPHINBENCH_JUDGE_MAX_RETRIES=8 DOLPHINBENCH_JUDGE_ENDPOINT="$LLM_BASE_URL/chat/completions" \
    "${limits[@]}" \
    systemd-inhibit --what=sleep:idle:handle-lid-switch --why=dolphinbench \
    .venv/bin/python -m harness.runner "$2" --config "bench/$1.yaml" --confirm-paid-calls

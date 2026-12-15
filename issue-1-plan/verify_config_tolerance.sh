#!/usr/bin/env bash
# night-shift issue #1 验证脚本（外部临时脚本，不提交）
# 用法: bash verify_config_tolerance.sh [仓库根目录]
set -u
ROOT="${1:-/workspace/night-shift-c48x874t}"
PY=python3
TOOL="$ROOT/tools/night_trigger.py"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
fail=0

mk() { printf '%s' "$2" > "$TMP/$1.json"; }

: > "$TMP/empty.json"                                            # 空文件
mk badjson    '{"night_run": {'                                  # JSON 语法错误
mk nonight    '{"other": 1}'                                     # 缺 night_run
mk missingkey '{"night_run": {"enabled": true, "window_end": "07:00", "queue_freeze_time": "18:00", "max_parallel": 4, "agent_command": "echo"}}'
mk nondict    '{"night_run": "oops"}'                            # night_run 非对象
mk badtime    '{"night_run": {"enabled": true, "window_start": "abc", "window_end": "07:00", "queue_freeze_time": "18:00", "max_parallel": 4, "agent_command": "echo"}}'

# absent 不创建：--config 指向不存在路径
bad=(absent empty badjson nonight missingkey nondict badtime)
for n in "${bad[@]}"; do
  out=$($PY "$TOOL" --check --config "$TMP/$n.json" 2>&1 >/dev/null); rc=$?
  if [ "$rc" -eq 0 ]; then echo "FAIL[$n] 期望非零退出码，实际 0"; fail=1; continue; fi
  [ "$rc" -ne 2 ] && echo "WARN[$n] 退出码 $rc（方案约定 2）"
  if ! printf '%s' "$out" | grep -q '\[config\]'; then echo "FAIL[$n] stderr 缺少 [config] 前缀"; fail=1; continue; fi
  if ! printf '%s' "$out" | grep -qF "$TMP/$n.json"; then echo "FAIL[$n] stderr 未包含配置文件路径"; fail=1; continue; fi
  if printf '%s' "$out" | grep -q 'Traceback'; then echo "FAIL[$n] 仍然打印 traceback"; fail=1; continue; fi
  echo "PASS[$n] rc=$rc | $(printf '%s' "$out" | head -1)"
done

# 正常配置：行为不变
norm=$($PY "$TOOL" --check 2>&1); rc=$?
if [ "$rc" -ne 0 ]; then echo "FAIL[valid] 正常配置 --check 退出码 $rc"; fail=1
elif ! printf '%s' "$norm" | grep -q '^enabled='; then echo "FAIL[valid] 输出格式变化"; fail=1
else echo "PASS[valid] rc=0 | $(printf '%s' "$norm" | head -1)"; fi

# 自检：语法可编译
$PY -m py_compile "$TOOL" || { echo "FAIL[compile]"; fail=1; }

[ "$fail" -eq 0 ] && echo "== ALL PASS ==" || echo "== HAS FAILURES =="
exit "$fail"

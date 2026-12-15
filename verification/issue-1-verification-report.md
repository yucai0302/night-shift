# issue #1「night_trigger.py 的配置加载缺乏容错」独立验证报告

- 仓库：`yucai0302/night-shift` <https://github.com/yucai0302/night-shift/issues/1>
- 基线：`main@8896046`（sync: 同步最新 night-shift — 新增 Jev 准入预评分工具）
- 待验证：`fix/issue-1-config-error-handling@412c8c1`（fix(trigger): 配置加载统一容错，坏配置友好报错并退出码 2）
- 验证角色：测试工程师（独立验证，**未改动任何代码、未推送**）
- 验证时间：2026-12-15 10:20~10:25（Asia/Shanghai）
- 环境：Linux、Python 3.13.5、git 2.47.3、非 root 用户 `trae`
- 验证方式：在 `/tmp/verify` 下克隆两份代码树（`fix`=412c8c1、`base`=8896046），用脚本 `run_cases.py` 逐用例执行并断言；工作区仓库 `/workspace/night-shift-ropqs3go` 全程只做了 `git fetch`（仅新增远端跟踪引用，工作树干净）

## 一、结论

**通过（19/19 必测用例 + 3 项补充用例全部 PASS）**

- issue 原始诉求（`load_config` 对文件缺失 / JSON 非法给出明确提示并以非零码退出）已满足，且超出诉求覆盖了必填字段、类型、时间格式校验，坏配置**一次报全**、**无 traceback**、退出码统一为 `2`。
- 开发自测声称的「14 项全过、`--check` 输出零变化、`--run --force` dry_run 正常」经独立复跑**得到确认**，且实际覆盖用例数多于自测声明。
- 未发现回归：`--check` 文本输出与 main 逐行一致（仅 `now=` 变化），`--install` 输出与 main 完全一致，`jev_gate selftest` 仍 12 项 OK。
- 遗留风险为环境与设计取舍层面（见第五节），不阻塞合入。

## 二、改动范围与提交核验

| 检查项 | 结果 | 证据 |
|---|---|---|
| 远端分支指向 | 一致 | `git ls-remote origin 'refs/heads/*'` → `412c8c1… refs/heads/fix/issue-1-config-error-handling` |
| HEAD 提交 | 一致 | `git rev-parse HEAD` → `412c8c1c5e6c2ac144ef88fea06d18ef551ee6e9` |
| 与基线关系 | 线性单提交 | `git merge-base --is-ancestor 8896046 412c8c1` 成立；`git log 8896046..412c8c1` 仅 1 条 |
| diff 文件范围 | 符合白名单 | `git diff --name-status 8896046 412c8c1` → `M TRIGGER.md`、`M tools/night_trigger.py`（+163/−18） |
| 协议层 md | 零改动 | 同一条 diff 中无 `CONTRACT.md`/`GUARDRAILS.md`/`BUDGET.md`/`SCHEDULING.md`/`SPEC_GRILL.md`/`PLAYBOOK.md`/`FLOW.md` |
| adapters/ | 零改动 | diff 未涉及 `adapters/` |
| 其他代码 | 零改动 | `tools/jev_gate.py`、`tools/tests/`、`night-shift.config.json` 均不在 diff 中（config 两版 `diff` 为 SAME） |
| 推送方式 | 非 force（无重写迹象） | 远端 tip 是 `main` 的**直接快进子提交**，单提交线性历史；若曾 force push 覆盖旧提交，远端历史不会保持「main→412c8c1」单链。注：git 协议无远端 reflog，无法 100% 反证，但无任何分叉/丢失提交证据 |

## 三、静态检查

| 检查 | 命令 | 结果 |
|---|---|---|
| 语法编译 | `python3 -m py_compile tools/night_trigger.py` | fix rc=0、base rc=0 |
| 依赖 | AST 解析全部 import | `argparse, datetime, json, os, platform, re, subprocess, sys` → **全部标准库**，非标准库列表为空 |
| 新增依赖 | 与 base 对比 | 仅新增 `re`（标准库），无第三方包引入 |
| 旁路回归 | `python3 tools/jev_gate.py selftest` | fix `selftest OK: 12 checks`（rc=0），base 同 |

## 四、用例表与证据

断言基线（每条坏配置用例都同时断言）：退出码 `== 2`、stderr 含 `[config]`、stderr 含配置文件**绝对路径**、stdout+stderr 均**不含 traceback**。

### 4.1 坏配置用例（7 类要求 + 3 类扩展）

| ID | 场景 | 构造 | rc | 关键 stderr / stdout | 断言 |
|---|---|---|---|---|---|
| B1 | 文件不存在 | `--check --config <不存在路径>` | 2 | `[config] 找不到配置文件` ⏎ `配置文件：/tmp/verify/tmp/cfg_psvxdc5p/not-here.json` ⏎ `请创建该文件（可复制仓库内的 night-shift.config.json 模板）…` | PASS（5/5，含无 traceback） |
| B2 | 坏 JSON（尾逗号） | `{ "night_run": { "enabled": true, } }` | 2 | `[config] JSON 解析失败（第 1 行第 33 列）：Illegal trailing comma before end of object` + 绝对路径 | PASS（7/7，含行列号） |
| B3 | 缺 `night_run` | `{"something": {}}` | 2 | `[config] 顶层缺少 "night_run" 对象` + 绝对路径 | PASS（6/6） |
| B4 | 缺多个必填字段（**相对路径传入**） | `{"night_run":{"enabled":true,"max_parallel":4}}`，`--config cfg.json` | 2 | `[config] 缺少必填字段：window_start、window_end、queue_freeze_time、agent_command` ⏎ `配置文件：/tmp/verify/tmp/cfg_2cvznayp/cfg.json` | PASS（11/11）：**4 个缺失一次报全**，且相对路径被转成**绝对路径** |
| B5 | 仅缺 `window_start` | 正常配置删 1 键 | 2 | `[config] 缺少必填字段：window_start` | PASS（6/6），精确点名单个字段 |
| B6 | 非法时间 `abc` | `window_start="abc"` | 2 | `[config] window_start 格式错误：时间必须写成 "HH:MM"，如 "22:00"（当前为 "abc"）` | PASS（6/6） |
| B7 | 越界时间 `25:00` | `window_end="25:00"` | 2 | `[config] window_end 格式错误：小时需在 0~23、分钟需在 0~59 之间（当前为 "25:00"）` | PASS（7/7） |
| B8 | 类型错误（4 种同时） | `enabled="true"`、`max_parallel="4"`、`queue_freeze_time=1800`（数字）、`agent_command="  "` | 2 | 4 行 `[config] …`：`enabled 必须是 true 或 false，当前为 "true"` / `max_parallel 必须是大于 0 的整数，当前为 "4"` / `agent_command 必须是非空字符串` / `queue_freeze_time 必须是 "HH:MM" 字符串，当前为 1800` | PASS（9/9），**多问题一次报全** |
| B9 | 多类问题混合 | 缺 `agent_command` + `max_parallel=0` + `window_end="25:00"` | 2 | 3 行 `[config]`（缺字段 / 取值 / 时间格式各一条） | PASS（8/8），跨类别一次报全 |
| B10 | `night_run` 类型错 | `{"night_run": "x"}` | 2 | `[config] "night_run" 必须是 JSON 对象` | PASS（6/6） |
| B11 | `dry_run` 类型错 | `dry_run="yes"` | 2 | `[config] dry_run 必须是 true 或 false，当前为 "yes"` | PASS（6/6） |
| B12 | `--config` 指向目录 | `--check --config /tmp/verify/tmp/adir` | 2 | `[config] 配置文件读取失败：Is a directory` + 绝对路径 | PASS（OSError 分支，无 traceback） |
| B13 | 文件无读权限 | `chmod 000 cfg.json`（非 root 执行） | 2 | `[config] 配置文件读取失败：Permission denied` + 绝对路径 | PASS（OSError 分支，无 traceback） |

所有坏配置用例 stdout **均为空**，错误信息不会被混进正常输出。

### 4.2 兼容性 / 无回归用例

| ID | 场景 | 命令 | rc | 证据 | 断言 |
|---|---|---|---|---|---|
| C1 | 不补零时间仍接受 | `--check --config`（`window_start="22:0"`, `window_end="7:0"`） | 0 | stdout `window=22:0~7:0  now=10:22  in_window=False`，stderr 空、无 `[config]` | PASS |
| C2 | 正常配置 `--check` 与 main 一致 | 同一配置文件分别跑 fix / base | 0 / 0 | 忽略 `now=` 行后**逐行相等**、行数相等，stdout 完全一致：`enabled=True  dry_run=True` / `window=11:36~12:00 …` / `queue_freeze_time=18:00  max_parallel=4` / `agent_command=echo noop` | PASS |
| C3 | `--run --force` + `dry_run=true` | `--run --force --config` | 0 | 打印状态 4 行 + `[dry_run] 只打印不执行。关闭请把 dry_run 改为 false`，stderr 空 | PASS |
| C4 | `--uninstall` + 配置缺失 | `--uninstall --config <不存在>` | 0 | `[uninstall] 请手动从 crontab 删除 night_trigger 相关行` | PASS（修复前为 traceback/rc=1） |
| C5 | `--uninstall` + 配置损坏 | `--uninstall --config <非 JSON 文件>` | 0 | 同上 | PASS |
| C6 | `--run` + 配置缺失 | `--run --config <不存在>` | 2 | `[config] 找不到配置文件` + 绝对路径，无 traceback | PASS |
| C7 | `--run --force` + `enabled=false` | 正常跳过 | 0 | `[skip] night_run.enabled=false，未执行…` | PASS |
| C8 | 仓库默认配置 `--check` | 在各自仓库根执行 `--check`（无 `--config`） | 0 / 0 | fix 与 base 忽略 `now=` 后一致（含真实 `agent_command=claude -p "…"` 长串） | PASS |
| C9 | `--install` 无回归 | `--install`（Linux 打印 cron 行） | 0 / 0 | fix 与 base 输出仅差克隆目录绝对路径（`/tmp/verify/fix` vs `/tmp/verify/base`），cron 内容一致 | PASS |
| C10 | 未知字段容忍 | 配置含拼错字段 `windwo_start` 与 `unknown_key` | 0 | 正常输出，未知键静默忽略（设计如此，见风险 R4） | PASS（记录行为） |
| C11 | `max_parallel=4.0` | 浮点 | 2 | `[config] max_parallel 必须是大于 0 的整数，当前为 4.0` | PASS（严格 int 校验） |

### 4.3 基线（main@8896046）同场景对照 —— 证明 issue 描述的缺陷真实存在

| ID | 场景 | main 表现 | fix 表现 |
|---|---|---|---|
| D1 | 配置缺失 | rc=1 + 完整 traceback（`FileNotFoundError: [Errno 2] No such file or directory`） | rc=2 + 三行友好提示 |
| D2 | 缺 `window_start` | rc=1 + traceback（`KeyError: 'window_start'`，崩在 `status_line`） | rc=2 + `缺少必填字段：window_start` |
| D3 | 时间越界 `25:00` | **rc=0，静默按 1500 分钟计算**（错误配置被当成有效） | rc=2 + 明确指出越界 |
| D4 | `--uninstall` + 配置缺失 | rc=1 + traceback（无法卸载定时任务） | rc=0 + 正常卸载 |

## 五、遗留风险

| # | 风险 | 影响 | 建议 |
|---|---|---|---|
| R1 | 未在 Python 3.10/3.11、Windows、macOS 实测（本环境仅 Python 3.13.5 / Linux） | `json.JSONDecodeError.msg` 文案与 `OSError.strerror` 随平台/Python 版本变化，属提示文本差异，不影响退出码与 `[config]` 前缀 | 若需严格多版本保障，后续在 3.10 上补跑一次同 harness |
| R2 | Windows 分支（`schtasks` 注册/删除）未实测 | `--uninstall` 在 Windows 走 `subprocess.call`，本次仅验证了「不读配置、先返回」的分支顺序 | 合入后如需 Windows 支持，由运维在 Windows 补一条冒烟 |
| R3 | 校验只覆盖「必填字段 + 类型/取值 + 时间格式」，未见 `window_start == window_end`、`queue_freeze_time` 与窗口的相对关系等**语义校验** | 如 `window_start` 与 `window_end` 相同会导致 `in_window` 恒为 False，静默永不执行 | 属本次 issue 范围外的增强，建议另开 issue，不在本分支扩大改动 |
| R4 | 未知/拼错字段名被静默忽略（仅当必填字段齐全时） | 例如把可选键拼错不会有任何提示；若拼错的是必填键则会被「缺少必填字段」捕获，风险有限 | 如需更严，可后续加「未知字段告警」，但会破坏向前兼容，暂不建议 |
| R5 | `dry_run=false` 的真实执行路径（`subprocess.run(agent_command)` 写 `reports/logs`）本次**故意未跑** | 会实际调用 `claude -p` 并产生日志副作用，超出只读验证边界；该路径本次 diff 未改动（`run()` 主体与 base 一致） | 如需覆盖，可在隔离环境把 `agent_command` 换成 `echo` 单独跑一条 |
| R6 | 两仓库均无 CI，本次 harness 为一次性脚本（位于 `/tmp/verify/run_cases.py`，未提交） | 后续同类改动无自动回归，问题可能复发 | 建议后续任务把该 harness 固化为 `tools/tests/test_night_trigger_config.py`（标准库 `unittest` 即可，零依赖），纳入团队回归清单 |

## 六、复现方式（只读）

```bash
# 1. 取两版代码树（不触碰工作区工作树）
git clone https://github.com/yucai0302/night-shift.git /tmp/verify/fix
cd /tmp/verify/fix && git checkout -B ver/fix origin/fix/issue-1-config-error-handling
git worktree add -B ver/main /tmp/verify/base 8896046

# 2. 单条用例示例（坏配置）
printf '{ "night_run": { "enabled": true, } }' > /tmp/bad.json
python3 /tmp/verify/fix/tools/night_trigger.py --check --config /tmp/bad.json; echo "rc=$?"
# → [config] JSON 解析失败（第 1 行第 33 列）…  / 配置文件：/tmp/bad.json  / rc=2

# 3. 输出零变化对照（忽略 now= 行）
diff <(python3 /tmp/verify/fix/tools/night_trigger.py --check  | grep -v 'now=') \
     <(python3 /tmp/verify/base/tools/night_trigger.py --check | grep -v 'now=')
```

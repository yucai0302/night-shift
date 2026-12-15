# Issue #1 处理方案 — night_trigger.py 的配置加载缺乏容错

- 仓库：`yucai0302/night-shift`（团队注册仓库 `night-shift`，非 legacy2mcp / memory-loop）
- Issue：https://github.com/yucai0302/night-shift/issues/1 （state=open，label/status=Backlog，评论数 0）
- 基线分支：`main` @ `8896046`（sync: 同步最新 night-shift — 新增 Jev 准入预评分工具）
- 类型：bug（健壮性 / 可观测性）
- 信息完整度：足以开工（复现路径明确，无对外接口歧义）；无待澄清问题
- 本文件为分析与规划产物，未改任何代码、未建分支、未推送

> 说明：`issue-1-plan/` 是本次分析的临时目录（未纳入版本跟踪），开发落地前请勿提交；`verify_config_tolerance.sh` 可按需改写为仓库内回归脚本，或仅作临时验证使用。

---

## 1. 根因

配置加载是全流程唯一入口，却没有任何边界处理，且校验责任被推给了 `status_line()` 的硬取值。

### 1.1 代码定位

| 位置 | 现状 | 问题 |
|---|---|---|
| [night_trigger.py#L28-L30](file:///workspace/night-shift-c48x874t/tools/night_trigger.py#L28-L30) `load_config` | `open()` + `json.load(f)["night_run"]`，无 try/except | 文件缺失 / JSON 损坏 / 缺 `night_run` 全部裸抛异常 |
| [night_trigger.py#L126](file:///workspace/night-shift-c48x874t/tools/night_trigger.py#L126) `main` | `cfg = load_config(args.config)`，未捕获 | 异常上抛到 `sys.exit(main())`，打印 traceback，退出码 1 |
| [night_trigger.py#L45-L56](file:///workspace/night-shift-c48x874t/tools/night_trigger.py#L45-L56) `status_line` | `cfg["window_start"] / ["queue_freeze_time"] / ["max_parallel"] / ["agent_command"]` 硬取值 | 缺字段在渲染阶段才炸，报错位置远离真正原因 |
| [night_trigger.py#L33-L35](file:///workspace/night-shift-c48x874t/tools/night_trigger.py#L33-L35) `parse_hhmm` | `s.split(":")` 直接解包 | 非 `HH:MM` 输入抛 `ValueError`，且 `"22:0"` 会被静默当成 22:00 |

### 1.2 实测复现（当前代码，基线证据）

```
$ python3 tools/night_trigger.py --check --config <不存在>        → FileNotFoundError, EXIT=1
$ python3 tools/night_trigger.py --check --config <空文件>        → JSONDecodeError(Expecting value 1:1), EXIT=1
$ python3 tools/night_trigger.py --check --config <'{"night_run": {'>  → JSONDecodeError(1:16), EXIT=1
$ python3 tools/night_trigger.py --check --config <缺 night_run>   → KeyError: 'night_run', EXIT=1
$ python3 tools/night_trigger.py --check --config <night_run 为字符串> → TypeError: string indices must be integers, EXIT=1
$ python3 tools/night_trigger.py --check --config <缺 window_start> → KeyError: 'window_start'（栈落在 status_line）, EXIT=1
$ python3 tools/night_trigger.py --check --config <window_start="abc"> → ValueError: not enough values to unpack, EXIT=1
$ python3 tools/night_trigger.py --check --config <window_start="22:0"> → 正常输出 "window=22:0~07:00", EXIT=0（静默错值）
$ python3 tools/night_trigger.py --uninstall --config <不存在>     → FileNotFoundError, EXIT=1（该分支本不需要配置）
```

全部为 stderr traceback + 退出码 1，无中文提示、无配置路径、无修复指引；在定时任务日志里与「agent 命令自身失败」无法区分。

### 1.3 影响面

- 直接用户：`--check`（配置自检）、`--run`（夜间无人值守）、`--install`（注册定时任务）三条路径都被配置异常打断。
- `--run` 是最痛场景：夜间 cron/schtasks 静默失败，次日只能看到空报告，排障需翻 traceback 且不知道是哪个配置文件。
- 影响范围仅限 `tools/night_trigger.py` 与触发相关文档；协议层（CONTRACT / GUARDRAILS / BUDGET / SCHEDULING / SPEC_GRILL / PLAYBOOK）与 `adapters/` 不受影响，也不应改动。

---

## 2. 改动范围

### 2.1 要改

| 文件 | 改动 |
|---|---|
| `tools/night_trigger.py` | 新增 `ConfigError` + `REQUIRED_KEYS` / `TIME_KEYS`；重写 `load_config`（捕获文件/JSON/键/类型错误并转中文提示）；新增 `_validate`（必填字段 + 类型 + `HH:MM` 格式）；`main` 捕获 `ConfigError` → stderr + 退出码 2；`--uninstall` 前置，不再依赖配置文件 |
| `TRIGGER.md` | 配置表补「必填」列；新增「配置报错与退出码」小节（三类典型报错样例 + 退出码表 + 排查顺序） |

### 2.2 明确不改

- `DEFAULT_CONFIG` 默认路径、`--check / --run / --install / --uninstall` 的 CLI 语义与正常输出格式
- `night-shift.config.json` 的现有取值
- `run()` 返回 agent 命令 returncode 的既有语义
- 协议层 md 与 `adapters/`；不改 `CONTRACT.md` 中「只跑 approved / 不落主干」等契约语义
- 不引入第三方依赖（只用 `re`、`os`、`sys`，保持零依赖、Python 3.8+ 兼容）

---

## 3. 实现步骤

### Step 1 — 新增异常类型与字段常量

```python
class ConfigError(Exception):
    """配置读取/校验失败；消息即面向用户的中文提示。"""

REQUIRED_KEYS = ("enabled", "window_start", "window_end",
                 "queue_freeze_time", "max_parallel", "agent_command")
TIME_KEYS = ("window_start", "window_end", "queue_freeze_time")
CONFIG_HINT = "详见 TRIGGER.md「配置」与「配置报错与退出码」。"
```

`dry_run` 不进 `REQUIRED_KEYS`（现有代码用 `cfg.get("dry_run", False)`，保持可选）。

### Step 2 — 统一错误消息模板

所有配置错误走同一形状，方便 grep 与阅读：

```
[config] <一句话问题>
         配置文件：<绝对路径>
         <可选：原因/修复指引>
         详见 TRIGGER.md「配置」与「配置报错与退出码」。
```

要点：
- 前缀 `[config]` 与现有 `[skip] / [run] / [done] / [install]` 输出风格一致，便于在定时任务日志里定位
- 路径统一 `os.path.abspath(path)` 后再打印，避免 `--config ./x.json` 之类相对路径在日志里无法定位
- 一次报全：缺多个必填字段时用「、」连接全部列出，不要逐个报

### Step 3 — 重写 `load_config(path)`

捕获顺序（`FileNotFoundError` / `PermissionError` 是 `OSError` 子类，必须排在 `OSError` 前）：

1. `FileNotFoundError` → 「配置文件不存在」+ 提示检查 `--config` 或按文档创建
2. `PermissionError` → 「配置文件无读取权限」
3. `json.JSONDecodeError` → 「配置文件不是合法 JSON（第 N 行第 M 列：<e.msg>）」+ 常见原因（多余逗号 / 缺引号 / 写了注释）；`e.pos == 0` 时追加「文件为空，或开头就缺少内容」
4. 其余 `OSError` → 「配置文件读取失败：<strerror>」
5. 顶层不是对象 → 「配置顶层必须是 JSON 对象，当前为 list/str/...」
6. 缺 `night_run` → 「配置缺少顶层键 "night_run"」+ 正确结构样例
7. `night_run` 不是对象 → 「night_run 必须是 JSON 对象，当前为 str/...」
8. 缺必填字段 → 「配置缺少必填字段：night_run.a、night_run.b」
9. 调用 `_validate(cfg, path)` 做类型/格式校验，通过后返回 `cfg`

### Step 4 — 新增 `_validate(cfg, path)`

| 字段 | 规则 | 报错示例 |
|---|---|---|
| `window_start` / `window_end` / `queue_freeze_time` | `re.fullmatch(r"(\d{1,2}):(\d{2})")` 且 时 ≤23、分 ≤59 | `字段 night_run.window_start 格式错误：'abc' 不是 HH:MM（例 "22:00"）` |
| `enabled` | `bool` | `字段 night_run.enabled 必须是 true/false，当前为 'yes'` |
| `max_parallel` | `int` 且 `>=1`（需显式排除 `bool`，因为 `isinstance(True, int)` 为真） | `字段 night_run.max_parallel 必须是 >=1 的整数，当前为 '4'` |
| `agent_command` | 非空 `str`（`strip()` 后非空） | `字段 night_run.agent_command 必须是非空字符串` |
| `dry_run`（若存在） | `bool` | `字段 night_run.dry_run 必须是 true/false，当前为 'no'` |

注意：`status_line` 与 `run` 保持现状的硬取值，不再各自 try/except —— 校验只在 `load_config` 边界做一次，避免同一错误在多处重复提示，也保证正常路径输出零变化。

### Step 5 — `main` 捕获并返回退出码 2

```python
    cfg = None
    if not args.uninstall:
        try:
            cfg = load_config(args.config)
        except ConfigError as e:
            print(str(e), file=sys.stderr)
            return 2
```

`--uninstall` 提前跳过配置加载：该操作与配置内容无关，坏配置不应阻止用户卸载定时任务（顺带修复 `--uninstall --config <不存在>` 也崩的问题）。

### Step 6 — `TRIGGER.md` 补文档

1. 配置表增加「必填」列，注明 `dry_run` 可选、其余 6 项必填
2. 新增小节「配置报错与退出码」：

| 退出码 | 含义 |
|---|---|
| 0 | 正常（含 `--check` 通过、`--run` 内被 skip/dry_run 拦住） |
| 2 | 配置错误：文件缺失 / JSON 损坏 / 缺字段 / 字段格式非法，stderr 以 `[config]` 开头 |
| 1 | 其他未预期异常；`--run` 时也可能是 agent 命令自身的返回码 |

3. 给三类典型报错的实际输出样例（文件不存在 / JSON 损坏 / 缺字段），并给出排查顺序：先 `--check`，再看 stderr 首行，再核对 `night_run` 结构

### Step 7 — 自检

`python -m py_compile tools/night_trigger.py`；`python tools/night_trigger.py --check` 与改动前逐字节对比一致。

---

## 4. 验证计划

脚本已备好：[verify_config_tolerance.sh](computer:///workspace/night-shift-c48x874t/issue-1-plan/verify_config_tolerance.sh)，纯 bash + 标准库 Python，无新依赖。

```bash
bash issue-1-plan/verify_config_tolerance.sh            # 默认校验 /workspace/night-shift-c48x874t
bash issue-1-plan/verify_config_tolerance.sh <仓库根目录>  # 或指定路径
```

| # | 场景 | 断言 |
|---|---|---|
| V1 | `--config` 指向不存在路径 | 退出码非 0（约定 2）；stderr 含 `[config]` 与配置绝对路径；无 `Traceback` |
| V2 | 空文件 | 同上，提示指向 JSON 解析失败且提示文件为空 |
| V3 | `{"night_run": {`（JSON 损坏） | 同上，含行/列号 |
| V4 | `{"other": 1}`（缺 `night_run`） | 同上，报「缺少顶层键 night_run」 |
| V5 | 缺 `window_start` 等必填字段 | 同上，报「缺少必填字段：night_run.window_start」 |
| V6 | `{"night_run": "oops"}` | 同上，报「night_run 必须是 JSON 对象」 |
| V7 | `window_start="abc"` | 同上，报 `HH:MM` 格式错误 |
| V8 | 默认配置 `--check` | 退出码 0，首行 `enabled=...`，输出与基线逐字节一致 |
| V9 | `max_parallel="4"` / `dry_run="no"` | 退出码 2，类型错误提示（补充项） |
| V10 | `--uninstall --config <不存在>` | 退出码 0，不再被配置阻断（补充项） |
| V11 | `python -m py_compile` | 通过；确认未新增 import 第三方包 |

**循环验证证据**：该脚本已在基线代码上跑过，7 个坏配置全部 FAIL（摘录 `FAIL[badtime] stderr 缺少 [config] 前缀 / Traceback...`），说明断言有效；也已在 /tmp 原型实现上跑过，7 项 + 正常路径全部 PASS（`rc=2`，首行分别为「配置文件不存在 / 不是合法 JSON（第 1 行第 16 列…）/ 缺少顶层键 "night_run" / 缺少必填字段：night_run.window_start / night_run 必须是 JSON 对象 / 字段 night_run.window_start 格式错误」），正常配置 `--check` 与 `--run --force`（`dry_run=true`）输出与基线逐字节一致。修复后应以「脚本 ALL PASS」为交付门槛。

---

## 5. 风险与回滚

| # | 风险 | 等级 | 缓解 |
|---|---|---|---|
| R1 | 格式校验把历史配置判非法（如 `"22:0"`、`max_parallel: "4"`） | 中 | 只对 6 个必填字段做强校验，时间放宽到 1-2 位小时；报错里直接给正确样例。若评审认为过于严格，可把 Step 4 的整体降级为 P2，仅保留 Step 3 的必填/文件/JSON 校验 |
| R2 | 退出码 2 与 agent 命令自身返回 2 混淆 | 低 | stderr 强制 `[config]` 前缀区分；`--run` 返回 agent code 的语义不变；退出码表写入 TRIGGER.md |
| R3 | Windows 控制台中文乱码（GBK 代码页） | 低 | 脚本原本就输出中文，属既有状况；如需要，可在 `main` 里加 `sys.stderr.reconfigure(errors="replace")`（3.7+，加 `hasattr` 保护），不引入依赖 |
| R4 | 有外部脚本 grep 旧 traceback 文本 | 极低 | 旧行为正是本 issue 要消除的噪音；不做兼容垫片 |
| R5 | 误触协议层 | 中 | 改动白名单仅 `tools/night_trigger.py` + `TRIGGER.md`；评审时检查 diff 不出现 CONTRACT/GUARDRAILS/BUDGET/SCHEDULING/SPEC_GRILL/PLAYBOOK/adapters |

**回滚**：改动集中在单个 Python 文件 + 一份文档，无数据迁移、无配置变更。
`git checkout main -- tools/night_trigger.py TRIGGER.md` 即可整体还原；`night-shift.config.json` 全程不修改，回滚后行为与 `8896046` 完全一致。

---

## 6. 交接清单（给开发 / 测试）

- 开发：从 `main@8896046` 建 `fix/issue-1-config-error-handling`；按 Step 1-7 落地；只提交 `tools/night_trigger.py`、`TRIGGER.md`（若采纳回归脚本再提交 `tools/tests/test_night_trigger_config.sh`）
- 测试：按 V1-V11 执行 `verify_config_tolerance.sh`，要求 `ALL PASS` + 基线 `--check` 输出逐字节一致
- 发布：合并后在 issue #1 回复改动文件、退出码约定、验证命令与结果，署名「nightshift 自动处理」
- 看板：请按团队规范为「分诊 / 方案规划 / 开发 / 自验证 / 发布与回复」建立 `[night-shift#1] 阶段` 任务，本文件可作方案规划阶段的输出物

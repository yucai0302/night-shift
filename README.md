# night-shift — Day/Night Division of Labor Protocol for AI Coding Agents

**English** | [中文](#中文)

**Humans make the calls by day; agents do the grinding by night.** Shift your AI token spend from "chatty prompting during expensive working hours" to "bulk execution on idle overnight compute":

- **Daytime (expensive hours)** — humans make judgment calls: requirement clarification (spec-grill), design review, sign-off
- **Night (idle compute)** — machines execute: only signed task cards run, in parallel, under a written protocol
- **Next morning** — humans read one morning report, review per-task branches, and accept or reject

## Acknowledgments

The daytime requirement-clarification component **spec-grill is adapted from the community open-source grill-me skill** — thanks to the original author. The original idea: "make the AI question you until the plan is bulletproof." Our modifications:

1. **Dual-mode routing**: requirements doc available → red-team stress-test mode; one-line request only → guided questioning mode
2. **Hard-bound output**: clarification doesn't end at "we talked it through" — it ends at a machine-checkable task card with a DoR (Definition of Ready) score ≥ 80
3. **Pipeline-oriented**: task cards feed straight into the night-runner overnight executor — clarification quality = overnight success rate

See `SPEC_GRILL.md` for details.

## Core Design

```mermaid
flowchart LR
    subgraph Day["Day · Human time (expensive hours)"]
        A["spec-grill clarification<br/>(questioning / red-team modes)"] --> B["Design + review sign-off"]
        B --> C["Task card into queue/<br/>DoR ≥ 80 admission gate"]
    end
    subgraph Night["Night · Idle compute"]
        C --> D["night-runner scheduler<br/>conflict_scope grouping"]
        D --> E["Parallel execution<br/>worktree isolation"]
        E --> F["Quality gates<br/>fail-fast"]
        F --> G["Branches + morning report"]
    end
    subgraph Morning["Next day · Human acceptance"]
        G --> H["Review<br/>merge / reject / re-clarify"]
        H -.->|"reject"| A
    end
```

- **Markdown folders are the single source of truth**, bound to no specific agent — Cursor / Codex / Claude Code / VSCode extensions are all thin-shell adapters that merely read the constraint layer
- 90% of overnight failures trace back to poorly packaged requirements, so the gate sits in the daytime (DoR scoring), not at night
- Parallel conflicts are **statically predicted before nightfall** (each task card declares a `conflict_scope`; overlapping scopes serialize, disjoint scopes parallelize) — never discovered at merge time

## Directory Structure

```
night-shift/
├── FLOW.md              # End-to-end flow: artifacts of each step and where they live
├── TRIGGER.md           # Overnight auto-trigger: schedule registration & parameters
├── night-shift.config.json  # Trigger config: on/off / time window / parallelism / agent command
├── tools/
│   ├── night_trigger.py # Cross-platform trigger (--check / --run / --install)
│   ├── jev_gate.py      # Daytime tool: task-card DoR pre-scoring via TypeSafe Jev (see below)
│   └── tests/jev_gate_fixtures/  # jev_gate red-team replay corpus (7 sample cards)
├── CONTRACT.md          # [Protocol] Overnight execution contract: signed cards only, no improv, fail-fast
├── GUARDRAILS.md        # [Protocol] Safety boundaries: no prod / secrets / external side effects
├── BUDGET.md            # [Protocol] Budget: token / duration / retry caps and overflow handling
├── SCHEDULING.md        # [Protocol] Scheduling: conflict_scope static grouping algorithm
├── PLAYBOOK.md          # [Protocol] Standard plays for 6 overnight-capable task types
├── SPEC_GRILL.md        # [Protocol] Daytime requirement clarification spec (spec-grill)
├── templates/
│   └── TASK_CARD.md     # Task card template (with DoR scoring sheet)
├── adapters/            # Thin-shell adapters per agent (see installation below)
├── queue/               # [Data] Signed task cards awaiting overnight execution
├── doing/  done/  failed/   # [Data] Task cards in each execution state
└── reports/             # [Data] Morning reports (the only thing humans read in the morning)
```

## Is This Folder a Skill? How Do Agents Actually "Execute" It?

**No.** `night-shift/` is the "protocol + data" layer — a set of markdown rule files and task cards. It is not auto-loaded by any AI by itself. What actually gets loaded are the **thin shells in adapters/**, and the mechanism differs per tool:

| Tool | Loading mechanism | Why it's guaranteed to be loaded |
|---|---|---|
| Claude Code / WorkBuddy | `SKILL.md` auto-loads when its description matches user intent | After installing the skill, saying "clarify this requirement" hits spec-grill, "run the night queue" hits night-runner; the SKILL.md's first instruction is "read the constraint files under night-shift/ first" |
| Codex | Repo-root `AGENTS.md` injected into every session | Rules are always present; they state which md to read in which scenario |
| Cursor | `.mdc` rule with `alwaysApply: true` | In context on every conversation |
| Trae | `.trae/rules/` project rule, apply mode "Always Apply" | Same as above |
| VSCode Copilot | `copilot-instructions.md` auto-injected | Same as above |

So the architecture is three layers:

```
Trigger layer    adapters/ (skill / AGENTS.md / .mdc / copilot-instructions)
                 ↓ First line of every adapter: "read the night-shift/ constraint layer first"
Protocol layer   night-shift/*.md (CONTRACT / GUARDRAILS / SCHEDULING / SPEC_GRILL...)
                 ↓ constrains
Data layer       queue/ doing/ done/ failed/ reports/ (task card & report lifecycle)
```

Two corollaries:

1. **Rule changes only touch protocol-layer md** — the adapters never change. This is the key to long-term maintainability for multi-IDE teams
2. **"Automatic night triggering" is not the IDE's job** — IDE scheduling capabilities are inconsistent (WorkBuddy/Codex cloud tasks have it; CC/Cursor local don't). So this package ships an IDE-agnostic trigger: `tools/night_trigger.py` + `night-shift.config.json`. One command `--install` registers an OS-level daily schedule; start time / on-off / parallelism / agent command are all in the config. See `TRIGGER.md`

## Getting Started (3 Steps)

> No "import" needed — everything is plain markdown. Copy files into place and it just works.

### Step 1: Put the `night-shift/` folder into your repo root and commit it

The constraint layer and task cards need version control (card sign-offs, state transitions, and reports all deserve git history). If multiple repos share one constraint set, keep a single copy in a shared location and point the adapter paths to it.

### Step 2: Copy one adapter for your agent

| Your tool | Which file | Where to put it |
|---|---|---|
| Claude Code | `adapters/SKILL.md` (overnight execution)<br/>`adapters/spec-grill-SKILL.md` (daytime clarification) | `~/.claude/skills/night-runner/SKILL.md`<br/>`~/.claude/skills/spec-grill/SKILL.md`<br/>(or project-level `.claude/skills/` with same names) |
| Codex | `adapters/AGENTS.md` | Merge content into repo-root `AGENTS.md` |
| Cursor | `adapters/cursor-night-shift.mdc` | Into `.cursor/rules/` |
| Trae | `adapters/trae-night-shift.md` | Into `.trae/rules/` (or paste as a project rule in settings, apply mode "Always Apply") |
| VSCode Copilot | `adapters/copilot-instructions.md` | Into `.github/copilot-instructions.md` |
| Other agents | Copy any one of the above | That agent's global rules/instructions location |

Adapter content is tiny — they just tell the agent: "read the constraint files under `night-shift/` before executing." **All rule changes go to the constraint-layer md; adapters are never touched.**

### Step 3: Run the flow

1. **Daytime**: tell your agent "clarify this requirement with spec-grill" — with a doc it runs red-team mode, without one it runs questioning mode; once the technical plan is settled it generates a task card, you sign off (`status: approved`) and drop it into `queue/`
2. **Night**: trigger night-runner (manually say "run the night queue", or register cron/scheduled task); it schedules, executes in parallel, and writes reports
3. **Next morning**: read the `reports/` morning report → review each task's branch diff → merge / reject (rejected tasks go back through clarification)

## Design Decisions at a Glance

| Decision | Conclusion |
|---|---|
| Task admission | V1 only admits machine-verifiable tasks (add tests / fix lint / dependency upgrades / docs); open-ended feature work gets split smaller first |
| Parallel conflicts | conflict_scope static grouping: overlap → serial, disjoint → parallel |
| Overnight failure | fail-fast: stop and write a report, never burn tokens on guesswork |
| Output | Everything lands on branches, never directly on main; merges happen after human review in the daytime |

### Daytime Tool: jev_gate.py (Jev DoR Pre-Scoring)

An optional spec-grill assistant: sends the task card to TypeSafe Jev (the System One decision model), which scores all six DoR dimensions with calibrated confidence plus one gate question ("does this card contain a fatal flaw that would fail overnight execution?"). Low-confidence dimensions tell you exactly where to dig deeper during clarification.

```bash
python night-shift/tools/jev_gate.py score <card>            # single card (JSON)
python night-shift/tools/jev_gate.py replay <dir> --out r.md # batch replay (MD+JSON report)
python night-shift/tools/jev_gate.py selftest                # 12 offline self-tests (no network)
```

- **Zero dependencies**: plain stdlib urllib, Python 3.8+; API key via `TYPESAFE_API_KEY` (or `TYPESAFE_API_KEY_FILE` pointing to a key file outside the repo)
- **Boundary** (see GUARDRAILS section 5): sends only task-card text, scans for secret-shaped strings before sending, degrades silently on failure; **pre-scoring is advisory only — it never replaces human sign-off**
- **Validation** (see `reports/2026-09-20/`): 3 historical cards replayed with zero false kills (89.5–95.5, all actually done); 7 red-team samples 7/7 as expected — 5 defective cards all blocked below 80, the secret-leak card refused locally before any network call
- Known edge case: single-dimension flaws (e.g. `conflict_scope: **`) separate less sharply (75.6); such statically detectable patterns should keep deterministic rule-based blocking

---

## 中文

**白天人做判断，夜间机器做执行。** 把企业 token 消费从"工作时间 prompt 陪聊"转移到"夜间闲时算力批量执行"：

- **白天（贵时段）**：人做判断 —— 需求澄清（spec-grill）、方案评审、签字准入
- **夜间（闲时算力）**：机器做执行 —— 只跑已签字任务卡，多任务并行，受约束层管控
- **次日早晨**：人只看晨间报告 + 各任务分支，做 review 验收

### 致谢

本项目的白昼需求澄清组件 **spec-grill 魔改自社区开源的 grill-me skill**，感谢原作者。原作思路是"让 AI 反问你直到方案无懈可击"；我们的改造点：

1. **双模式路由**：有需求文档 → red-team 挑刺模式；一句话需求 → 追问澄清模式
2. **强绑定产出**：澄清终点不是"聊明白了"，而是一张 DoR ≥ 80 的可机检任务卡
3. **服务于流水线**：任务卡直接对接 night-runner 夜间执行器，澄清质量 = 夜间成功率

详见 `SPEC_GRILL.md`。

### 核心设计

```mermaid
flowchart LR
    subgraph 白天["白天 · 人的时间（贵时段）"]
        A["spec-grill 需求澄清<br/>(追问 / red-team 双模式)"] --> B["方案设计 + 评审签字"]
        B --> C["任务卡入 queue/<br/>DoR ≥ 80 才准入"]
    end
    subgraph 夜间["夜间 · 闲时算力"]
        C --> D["night-runner 调度<br/>conflict_scope 分组"]
        D --> E["并行执行<br/>worktree 隔离"]
        E --> F["质量门禁<br/>失败即停"]
        F --> G["分支 + 晨间报告"]
    end
    subgraph 早晨["次日 · 人验收"]
        G --> H["Review<br/>合并 / 打回 / 补澄清"]
        H -.->|"打回"| A
    end
```

- **md 文件夹是唯一事实源**，不绑定任何特定 agent —— Cursor / Codex / Claude Code / VSCode 插件都只是读取约束层的薄壳适配器
- 夜间失败的根因 90% 是需求没封装好，所以闸门在白天（DoR 评分），不在夜间
- 并行冲突在**入夜前静态预测**（任务卡声明 conflict_scope，重叠的串行、不重叠的并行），不在合并时才发现

### 目录结构

```
night-shift/
├── FLOW.md              # 端到端流程：每一步的产物与存放位置
├── TRIGGER.md           # 夜间自动触发：定时注册与参数说明
├── night-shift.config.json  # 触发配置：开关/时间窗/并行度/agent命令
├── tools/
│   ├── night_trigger.py # 跨平台触发器（--check/--run/--install）
│   ├── jev_gate.py      # 白天工具：任务卡 DoR 预评分（TypeSafe Jev，见下文）
│   └── tests/jev_gate_fixtures/  # jev_gate 红队回放语料（7 张样本卡）
├── CONTRACT.md          # 【协议层】夜间执行契约：只跑签字卡、不即兴、失败即停
├── GUARDRAILS.md        # 【协议层】安全边界：禁动生产/密钥/外部副作用
├── BUDGET.md            # 【协议层】预算：token/时长/重试上限与超额处置
├── SCHEDULING.md        # 【协议层】调度：conflict_scope 静态分组算法
├── PLAYBOOK.md          # 【协议层】6 类可入夜任务的标准打法
├── SPEC_GRILL.md        # 【协议层】白昼需求澄清规范（spec-grill）
├── templates/
│   └── TASK_CARD.md     # 任务卡模板（含 DoR 评分表）
├── adapters/            # 各 agent 薄壳适配器（见下方安装）
├── queue/               # 【数据层】存已签字、待夜间执行的任务卡
├── doing/  done/  failed/   # 【数据层】存各个执行状态流转的任务卡
└── reports/             # 【数据层】存晨间报告（人类早晨唯一要看的东西）
```

### 这个文件夹是 skill 吗？AI 怎么"执行到"它？

**不是。** `night-shift/` 是「协议 + 数据」层——一堆 markdown 规则文件和任务卡，它自己不会被任何 AI 自动加载。真正被 AI 执行到的是 **adapters/ 里的薄壳**，机制因工具而异：

| 工具 | 加载机制 | 为什么能保证被执行到 |
|---|---|---|
| Claude Code / WorkBuddy | `SKILL.md` 的 description 匹配用户意图时自动加载 | 装了 skill 后，说"澄清需求"命中 spec-grill，说"跑夜间队列"命中 night-runner；SKILL.md 第一条指令就是"先读 night-shift/ 下的约束文件" |
| Codex | 仓库根 `AGENTS.md` 每次会话自动注入上下文 | 规则永远在场，里面写明了什么场景读哪个 md |
| Cursor | `.mdc` 规则 `alwaysApply: true` | 每次对话都在上下文里 |
| Trae | `.trae/rules/` 项目规则，应用模式选「Always Apply」 | 同上 |
| VSCode Copilot | `copilot-instructions.md` 自动注入 | 同上 |

所以架构是三层：

```
触发层   adapters/（skill / AGENTS.md / .mdc / copilot-instructions）
          ↓ 每个适配器第一句："先读 night-shift/ 约束层"
协议层   night-shift/*.md（CONTRACT / GUARDRAILS / SCHEDULING / SPEC_GRILL...）
          ↓ 约束
数据层   queue/ doing/ done/ failed/ reports/（任务卡与报告的流转）
```

两个推论：

1. **改规则只改协议层 md**，四个适配器永远不用动——这是多 IDE 团队能长期维护的关键
2. **"夜间自动触发"不归 IDE 管**——各 IDE 定时能力不齐（WorkBuddy/Codex 云任务有，CC/Cursor 本地没有）。所以本包自带与 IDE 无关的触发器：`tools/night_trigger.py` + `night-shift.config.json`，一条命令 `--install` 注册 OS 每日定时，开始时间/开关/并行度/agent 命令全在配置里改，详见 `TRIGGER.md`

### 拿到压缩包怎么用（三步）

> 不需要"导入"，全部是纯 markdown 文件，拷到对应位置即可生效。

#### 第 1 步：把 `night-shift/` 文件夹放进你的仓库根目录，并提交 git

约束层和任务卡需要版本化（任务卡签字、流转、报告都该有 git 历史）。如果多个仓库共用一套约束，也可以只放一份在共享位置，让适配器里的路径指向它。

#### 第 2 步：按你用的 agent，拷一个适配器

| 你的工具 | 拷哪个文件 | 拷到哪里 |
|---|---|---|
| Claude Code | `adapters/SKILL.md`（夜间执行）<br/>`adapters/spec-grill-SKILL.md`（白天澄清） | `~/.claude/skills/night-runner/SKILL.md`<br/>`~/.claude/skills/spec-grill/SKILL.md`<br/>（或项目级 `.claude/skills/` 下同名目录） |
| Codex | `adapters/AGENTS.md` | 合并内容到仓库根的 `AGENTS.md` |
| Cursor | `adapters/cursor-night-shift.mdc` | `.cursor/rules/` 目录下 |
| Trae | `adapters/trae-night-shift.md` | `.trae/rules/` 目录下（或在设置中心创建项目规则后粘贴内容，应用模式选 Always Apply） |
| VSCode Copilot | `adapters/copilot-instructions.md` | `.github/copilot-instructions.md` |
| 其他 agent | 任选上面一个照抄 | 该 agent 的全局规则/指令位置 |

适配器内容极少——它们只是告诉 agent："执行前先读 `night-shift/` 下的约束文件"。**所有规则改动只改约束层 md，不用动适配器。**

#### 第 3 步：开始跑流程

1. **白天**：跟 agent 说"用 spec-grill 澄清这个需求"——有文档走 red-team 挑刺，没文档走追问；讨论出技术方案后生成任务卡，你确认签字（`status: approved`）放进 `queue/`
2. **夜间**：触发 night-runner（手动一句"跑夜间队列"，或配 cron/定时任务），它自动调度、并行执行、写报告
3. **次日早晨**：看 `reports/` 晨间报告 → 逐任务看分支 diff → 合并 / 打回（打回的任务重新走澄清）

### 设计决策摘要

| 决策点 | 结论 |
|---|---|
| 任务准入 | 第一版只放验收可机器化的任务（补测试/修 lint/依赖升级/文档等），开放式功能开发先拆小 |
| 并行冲突 | conflict_scope 静态分组：重叠串行、不重叠并行 |
| 夜间失败 | fail-fast：停下来写报告，绝不瞎试烧 token |
| 产出方式 | 全部走分支，绝不直接落主干，合并发生在白天人工 review 后 |

### 白天工具：jev_gate.py（Jev 准入预评分）

spec-grill 阶段可选的辅助工具：把任务卡发给 TypeSafe Jev（System One 决策模型），对 DoR 六维逐维打校准分 + 一个总闸判断（"该卡存在会导致夜间执行失败的重大缺陷吗"），低置信度维度提示 grill 重点深挖。

```bash
python night-shift/tools/jev_gate.py score <卡路径>          # 单卡评分（JSON）
python night-shift/tools/jev_gate.py replay <目录> --out r.md # 批量回放（MD+JSON 报告）
python night-shift/tools/jev_gate.py selftest                 # 12 项离线自测（不联网）
```

- **零依赖**：纯标准库 urllib 直调，Python 3.8+；密钥经 `TYPESAFE_API_KEY`（或 `TYPESAFE_API_KEY_FILE` 指向仓库外密钥文件）提供
- **边界**（见 GUARDRAILS 第五节）：只发任务卡文本，发送前密钥特征扫描，失败静默降级；**预评分仅为建议，不替代人类签字**
- **验证结论**（见 `reports/2026-09-20/`）：3 张历史卡回放无误杀（89.5~95.5 分，与实际 done 一致）；7 张红队样本 7/7 命中——5 张缺陷卡全部 <80 被拦、密钥卡本地拒发
- 已知边界 case：仅 scope 失控的单维度硬伤分离度较小（75.6 分），此类可静态检测的模式建议保留确定性规则拦截

#!/usr/bin/env python3
"""night-trigger — night-shift 夜间队列触发器（跨平台，零依赖）。

用法：
  python tools/night_trigger.py --check      # 查看当前是否在夜窗口、是否启用
  python tools/night_trigger.py --run        # 在窗口内则执行夜间队列
  python tools/night_trigger.py --run --force  # 无视窗口立即执行（白天调试/补跑）
  python tools/night_trigger.py --install    # 注册 OS 每日定时任务（Windows 直接注册，Unix 打印 cron 行）
  python tools/night_trigger.py --uninstall  # 移除 Windows 定时任务

所有参数（开始时间、开关、并行度、agent 命令）都在 night-shift.config.json 里改，
不需要改本脚本。
"""
import argparse
import datetime
import json
import os
import platform
import re
import subprocess
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(SCRIPT_DIR)
DEFAULT_CONFIG = os.path.join(ROOT_DIR, "night-shift.config.json")
TASK_NAME = "night-shift-runner"

# status_line()/run() 直接取用的字段，缺任何一个都无法运行
REQUIRED_KEYS = (
    "enabled", "window_start", "window_end",
    "queue_freeze_time", "max_parallel", "agent_command",
)
TIME_KEYS = ("window_start", "window_end", "queue_freeze_time")
HHMM_RE = re.compile(r"^([0-9]{1,2}):([0-9]{1,2})$")


class ConfigError(Exception):
    """配置问题：由 main 统一输出友好提示并以退出码 2 结束。"""

    def __init__(self, path, problems, hint):
        super().__init__("; ".join(problems))
        self.path = os.path.abspath(path)
        self.problems = problems
        self.hint = hint


def load_config(path):
    """读取并校验 night-shift.config.json，返回 night_run 配置。

    所有配置问题都在这里一次报全（缺多个字段也只报一次），由 main 打印成
    「[config] <问题> / 配置文件：<绝对路径> / <修复指引>」并以退出码 2 结束。
    """
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f)
    except FileNotFoundError:
        raise ConfigError(
            path,
            ["找不到配置文件"],
            "请创建该文件（可复制仓库内的 night-shift.config.json 模板），或用 --config 指定正确路径",
        )
    except json.JSONDecodeError as e:
        raise ConfigError(
            path,
            [f"JSON 解析失败（第 {e.lineno} 行第 {e.colno} 列）：{e.msg}"],
            "请检查该位置附近的引号、逗号与括号，确保整个文件是合法 JSON",
        )
    except OSError as e:
        raise ConfigError(
            path,
            [f"配置文件读取失败：{e.strerror or e}"],
            "请检查文件权限后重试",
        )

    if not isinstance(raw, dict) or "night_run" not in raw:
        raise ConfigError(
            path,
            ['顶层缺少 "night_run" 对象'],
            '请把配置放在 {"night_run": { ... }} 下，字段含义见 TRIGGER.md 的配置表',
        )
    cfg = raw["night_run"]
    if not isinstance(cfg, dict):
        raise ConfigError(
            path,
            ['"night_run" 必须是 JSON 对象'],
            '请把 "night_run" 写成 { ... } 形式的对象',
        )

    problems = []
    missing = [k for k in REQUIRED_KEYS if k not in cfg]
    if missing:
        problems.append("缺少必填字段：" + "、".join(missing))
    problems.extend(_check_types(cfg))
    if problems:
        raise ConfigError(
            path,
            problems,
            "请对照 TRIGGER.md 配置表的「必填」列与取值说明修正后重试",
        )
    return cfg


def _check_types(cfg):
    """校验已出现字段的类型与取值，返回问题列表（不抛异常，便于一次报全）。"""
    problems = []
    for key in ("enabled", "dry_run"):
        if key in cfg and not isinstance(cfg[key], bool):
            problems.append(f"{key} 必须是 true 或 false，当前为 {_show(cfg[key])}")
    if "max_parallel" in cfg:
        v = cfg["max_parallel"]
        if isinstance(v, bool) or not isinstance(v, int) or v < 1:
            problems.append(f"max_parallel 必须是大于 0 的整数，当前为 {_show(v)}")
    if "agent_command" in cfg:
        v = cfg["agent_command"]
        if not isinstance(v, str) or not v.strip():
            problems.append(f"agent_command 必须是非空字符串，当前为 {_show(v)}")
    for key in TIME_KEYS:
        if key not in cfg:
            continue
        v = cfg[key]
        if not isinstance(v, str):
            problems.append(f'{key} 必须是 "HH:MM" 字符串，当前为 {_show(v)}')
            continue
        try:
            parse_hhmm(v)
        except ValueError as e:
            problems.append(f"{key} 格式错误：{e}（当前为 {_show(v)}）")
    return problems


def _show(value):
    return json.dumps(value, ensure_ascii=False)


def parse_hhmm(s):
    """把 "HH:MM" 转成当天分钟数；明显非法输入抛 ValueError。

    历史配置里 "22:0" 这类不补零写法继续兼容，避免误伤已有配置。
    """
    m = HHMM_RE.match(s)
    if not m:
        raise ValueError('时间必须写成 "HH:MM"，如 "22:00"')
    h, minute = int(m.group(1)), int(m.group(2))
    if h > 23 or minute > 59:
        raise ValueError("小时需在 0~23、分钟需在 0~59 之间")
    return h * 60 + minute


def in_window(now_minutes, start, end):
    if start <= end:  # 普通窗口，如 01:00-07:00
        return start <= now_minutes < end
    # 跨零点窗口，如 22:00-07:00
    return now_minutes >= start or now_minutes < end


def status_line(cfg):
    now = datetime.datetime.now()
    cur = now.hour * 60 + now.minute
    start, end = parse_hhmm(cfg["window_start"]), parse_hhmm(cfg["window_end"])
    inside = in_window(cur, start, end)
    return (
        f"enabled={cfg['enabled']}  dry_run={cfg.get('dry_run', False)}\n"
        f"window={cfg['window_start']}~{cfg['window_end']}  "
        f"now={now.strftime('%H:%M')}  in_window={inside}\n"
        f"queue_freeze_time={cfg['queue_freeze_time']}  max_parallel={cfg['max_parallel']}\n"
        f"agent_command={cfg['agent_command']}"
    ), inside


def log_path():
    d = os.path.join(ROOT_DIR, "reports", "logs")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, datetime.date.today().strftime("%Y-%m-%d") + "_trigger.log")


def run(cfg, force):
    msg, inside = status_line(cfg)
    print(msg)
    if not cfg["enabled"]:
        print("[skip] night_run.enabled=false，未执行。要开启请改 night-shift.config.json")
        return 0
    if not inside and not force:
        print("[skip] 当前不在夜窗口内。立即补跑请加 --force")
        return 0
    if cfg.get("dry_run"):
        print("[dry_run] 只打印不执行。关闭请把 dry_run 改为 false")
        return 0

    header = f"\n===== {datetime.datetime.now().isoformat(timespec='seconds')} trigger start =====\n"
    print(f"[run] 启动夜间队列，日志写入 {log_path()}")
    with open(log_path(), "a", encoding="utf-8") as log:
        log.write(header + msg + "\n")
        log.flush()
        proc = subprocess.run(
            cfg["agent_command"], shell=True, cwd=ROOT_DIR,
            stdout=log, stderr=subprocess.STDOUT, text=True,
        )
        log.write(f"===== exit code {proc.returncode} =====\n")
    print(f"[done] exit code = {proc.returncode}")
    return proc.returncode


def install(cfg):
    if platform.system() == "Windows":
        py = sys.executable
        trig = f'"{py}" "{os.path.abspath(__file__)}" --run'
        cmd = [
            "schtasks", "/Create", "/F", "/TN", TASK_NAME,
            "/TR", trig, "/SC", "DAILY", "/ST", cfg["window_start"],
        ]
        print("[install] " + " ".join(cmd))
        return subprocess.call(cmd)
    cron = f'{cfg["window_start"].split(":")[1]} {cfg["window_start"].split(":")[0]} * * * cd {ROOT_DIR} && {sys.executable} {os.path.abspath(__file__)} --run >> reports/logs/cron.log 2>&1'
    print("[install] 非 Windows 系统，请把下面这行加入 crontab（crontab -e）：\n")
    print(cron)
    return 0


def uninstall():
    if platform.system() == "Windows":
        return subprocess.call(["schtasks", "/Delete", "/F", "/TN", TASK_NAME])
    print("[uninstall] 请手动从 crontab 删除 night_trigger 相关行")
    return 0


def main():
    ap = argparse.ArgumentParser(description="night-shift 夜间队列触发器")
    ap.add_argument("--config", default=DEFAULT_CONFIG)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--check", action="store_true")
    g.add_argument("--run", action="store_true")
    g.add_argument("--install", action="store_true")
    g.add_argument("--uninstall", action="store_true")
    ap.add_argument("--force", action="store_true", help="无视夜窗口立即执行")
    args = ap.parse_args()

    # --uninstall 不需要配置，配置缺失或损坏时也应能正常移除定时任务
    if args.uninstall:
        return uninstall()

    try:
        cfg = load_config(args.config)
    except ConfigError as e:
        for problem in e.problems:
            print(f"[config] {problem}", file=sys.stderr)
        print(f"配置文件：{e.path}", file=sys.stderr)
        print(e.hint, file=sys.stderr)
        return 2

    if args.check:
        print(status_line(cfg)[0])
        return 0
    if args.run:
        return run(cfg, args.force)
    if args.install:
        return install(cfg)


if __name__ == "__main__":
    sys.exit(main())

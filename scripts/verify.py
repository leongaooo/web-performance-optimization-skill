"""一条命令跑完 README 的验收项，缺项就红。"""

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
checks = []


def record(name, ok, detail):
    checks.append((name, ok, detail))


def check_files():
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    front = re.match(r"^---\n(.*?)\n---\n", skill, re.S)
    has_name = bool(front and re.search(r"^name:\s*web-performance-optimization$", front.group(1), re.M))
    has_desc = bool(front and re.search(r"^description:", front.group(1), re.M))
    refs = list((ROOT / "references").glob("*.md"))
    ok = has_name and has_desc and len(refs) == 4
    record("技能被识别", ok, f"frontmatter name={has_name} description={has_desc} references={len(refs)}")


def check_tool():
    proc = subprocess.run(
        [sys.executable, "-B", str(ROOT / "scripts" / "har_summary.py"),
         str(ROOT / "examples" / "demo-orders.har"), "--marker", "/api/orders/summary"],
        capture_output=True, text=True, cwd=ROOT,
    )
    try:
        value = json.loads(proc.stdout)["document_to_marker_ms"]
    except (ValueError, KeyError):
        record("工具可用", False, "输出不是预期 JSON")
        return
    record("工具可用", value == 800.0, f"document_to_marker_ms={value}")


def check_tests():
    proc = subprocess.run(
        [sys.executable, "-B", str(ROOT / "scripts" / "test_har_summary.py")],
        capture_output=True, text=True, cwd=ROOT,
    )
    tail = (proc.stderr or proc.stdout).strip().splitlines()
    record("单测通过", proc.returncode == 0, tail[-1] if tail else "无输出")


def check_negative():
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    ok = "不触发" in skill
    record("反向不触发", ok, "SKILL.md 写明不触发的场景" if ok else "SKILL.md 缺不触发说明")


for check in (check_files, check_tool, check_tests, check_negative):
    try:
        check()
    except Exception as error:  # 缺文件等异常也要给出红项，而不是崩掉
        record(check.__name__, False, f"{type(error).__name__}")

for name, ok, detail in checks:
    print(f"{'PASS' if ok else 'FAIL'}  {name}  {detail}")

sys.exit(0 if all(ok for _, ok, _ in checks) else 1)

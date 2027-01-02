#!/usr/bin/env python3
"""Fail only on findings a change adds.
Usage: ratchet.py HEAD_DIR [BASE_DIR]    (without BASE_DIR every finding counts)
Tools and configs always come from HEAD_DIR, so a PR that adds a global or a rule applies it to both sides.
Findings are matched without line numbers, so moving code does not make old findings look new.
If LINT_FINDINGS names a file, the results are also written there as JSON for report.py."""
import collections, json, os, pathlib, re, shutil, subprocess, sys

head = pathlib.Path(sys.argv[1]).resolve()
base = pathlib.Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else None
ci = head / ".github" / "ci"

def run(cmd, cwd, ok=(0, 1)):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode not in ok:  # a broken tool must never look like a clean result
        sys.exit(f"{cmd[0]} failed ({r.returncode}):\n{r.stdout}{r.stderr}")
    return r

def custom(tree):
    out = run([sys.executable, str(ci / "checks.py"), str(tree)], tree, ok=(0, 10)).stdout
    for m in re.finditer(r"^(.+?):(\d+): \[(.+?)\] (.*)$", out, re.M):
        yield m[1], int(m[2]), m[3], m[4]

def luacheck(tree):
    if tree != head:  # luacheck resolves per-folder overrides relative to the config file
        shutil.copy(head / ".luacheckrc", tree / ".luacheckrc")
    targets = [d for d in ("lua", "scripts") if (tree / d).is_dir()]
    r = run([os.environ.get("LUACHECK", "luacheck"), *targets, "--codes", "--formatter", "plain"], tree, ok=(0, 1, 2))
    found = re.findall(r"^(.+?):(\d+):\d+: \((\w\d+)\) (.*)$", r.stdout, re.M)
    if r.returncode and not found:
        sys.exit(f"luacheck failed ({r.returncode}):\n{r.stdout}{r.stderr}")
    for m in found:
        yield m[0].replace("\\", "/"), int(m[1]), m[2], m[3]

def eslint(tree):
    js = ci / "node_modules" / "eslint" / "bin" / "eslint.js"
    r = run(["node", str(js), "-c", str(ci / "eslint.config.mjs"), "-f", "json", "ui"], tree)
    for f in json.loads(r.stdout):
        path = pathlib.Path(f["filePath"]).relative_to(tree).as_posix()
        for m in f["messages"]:
            if m["severity"] == 2:
                yield path, m.get("line", 0), m.get("ruleId") or "syntax", m["message"]

def actionlint(tree):
    exe = os.environ.get("ACTIONLINT", "actionlint")
    files = [str(p.relative_to(tree)) for p in (tree / ".github" / "workflows").glob("*.y*ml")]
    r = run([exe, "-shellcheck=", "-pyflakes=", "-format", "{{json .}}", *files], tree)
    for e in json.loads(r.stdout or "null") or []:
        yield e["filepath"].replace("\\", "/"), e["line"], e["kind"], e["message"]

total = 0
results = {"checks": {}, "new": [], "existing": []}
for check in (custom, luacheck, eslint, actionlint):
    old = collections.Counter((p, rule, msg) for p, _, rule, msg in check(base)) if base else collections.Counter()
    now = list(check(head))
    new = []
    for p, line, rule, msg in now:
        if old[(p, rule, msg)]:
            old[(p, rule, msg)] -= 1
            results["existing"].append({"check": check.__name__, "path": p, "line": line, "rule": rule, "message": msg})
        else:
            new.append((p, line, rule, msg))
    print(f"{check.__name__}: {len(now)} finding(s), {len(new)} new")
    for p, line, rule, msg in new:
        print(f"::error file={p},line={max(line, 1)},title={check.__name__} {rule}::{msg}")
        print(f"  {p}:{line}: [{rule}] {msg}")
    total += len(new)
    results["checks"][check.__name__] = {"total": len(now), "new": len(new)}
    results["new"] += [{"check": check.__name__, "path": p, "line": line, "rule": rule, "message": msg} for p, line, rule, msg in new]
if os.environ.get("LINT_FINDINGS"):
    pathlib.Path(os.environ["LINT_FINDINGS"]).write_text(json.dumps(results), "utf-8")
sys.exit(1 if total else 0)

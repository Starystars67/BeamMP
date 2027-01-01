#!/usr/bin/env python3
"""BeamMP-specific checks. Needs no game files. Usage: checks.py [repo_root]
Prints one "path:line: [rule] message" per finding.
Exit 0 = clean, 10 = findings, anything else = the checker itself failed."""
import collections, json, pathlib, re, shutil, subprocess, sys

root = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
found = []

def report(path, line, rule, msg):
    found.append(f"{path.relative_to(root).as_posix()}:{line}: [{rule}] {msg}")

def read(path):
    return path.read_text("utf-8-sig", errors="replace")

lua_files = sorted([*root.glob("lua/**/*.lua"), *root.glob("scripts/**/*.lua")])
ui_files = sorted(p for p in root.glob("ui/**/*") if p.suffix in (".js", ".vue", ".html") and "lib" not in p.parts)

# 1. syntax, with the same Lua dialect the game runs (LuaJIT: goto, \x escapes ...)
luajit = shutil.which("luajit")
if luajit:
    for f in lua_files:
        r = subprocess.run([luajit, "-bl", str(f)], capture_output=True, text=True, errors="replace")
        if r.returncode:
            err = (r.stderr.strip().splitlines() or ["unknown error"])[0]
            m = re.search(r":(\d+): (.*)", err)
            report(f, int(m[1]) if m else 0, "lua-syntax", m[2] if m else err)
else:
    try:
        from lupa import luajit21  # local fallback: pip install lupa
    except ImportError:
        sys.exit("need luajit on PATH, or the lupa Python package")
    load = luajit21.LuaRuntime().eval('function(s) local f, e = loadstring(s, "@x"); return e end')
    for f in lua_files:
        err = load(read(f))
        if err:
            m = re.search(r":(\d+): (.*)", err)
            report(f, int(m[1]), "lua-syntax", m[2])

# 2. Module.function must be exported by that module, including in Lua sent as a string
#    between the GE and VE VMs or from the UI, which no ordinary linter can see.
modules = {}
for f in lua_files:
    rel = f.relative_to(root).as_posix()
    if "/syncedControllers/" in rel or not rel.startswith("lua/"):
        continue
    name = rel[len("lua/ge/extensions/"):-4].replace("/", "_") if rel.startswith("lua/ge/extensions/") else f.stem
    s = read(f)
    modules[name] = set(re.findall(r"\bM\.(\w+)\s*=", s)) | set(re.findall(r"function\s+M[.:](\w+)", s)) \
        | set(re.findall(r"""\bM\[["'](\w+)["']\]\s*=""", s))
if modules:
    names = "|".join(sorted(map(re.escape, modules), key=len, reverse=True))
    ref = re.compile(r"(?:(?<![\w.])|(?<=\bextensions\.))(" + names + r")\s*[.:]\s*([A-Za-z_]\w*)")
    for f in lua_files + ui_files:
        for n, line in enumerate(read(f).split("\n"), 1):
            code = line.split("--")[0] if f.suffix == ".lua" else line
            for mod, fn in ref.findall(code):
                if fn not in modules[mod] and fn != "lua":
                    report(f, n, "not-exported", f"{mod}.{fn} is not exported by {mod}")

# 3. log(level, origin, message) takes three arguments
for f in lua_files:
    s = read(f)
    for m in re.finditer(r"(?<![\w.:])log\s*\(", s):
        before = s[s.rfind("\n", 0, m.start()) + 1:m.start()]
        if "--" in before or before.rstrip().endswith("function"):
            continue
        i, depth, args, quote = m.end(), 1, 1, None
        while i < len(s) and depth:
            c = s[i]
            if quote:
                if c == "\\":
                    i += 1
                elif c == quote:
                    quote = None
            elif c in "\"'":
                quote = c
            elif c in "([{":
                depth += 1
            elif c in ")]}":
                depth -= 1
            elif c == "," and depth == 1:
                args += 1
            i += 1
        if args != 3:
            report(f, s.count("\n", 0, m.start()) + 1, "log-args", f"log() called with {args} arguments, needs 3")

# 4. "a" .. x or "b" .. y parses as ("a" .. x) or ("b" .. y)
for f in lua_files:
    for n, line in enumerate(read(f).split("\n"), 1):
        if re.search(r"""\.\.\s*[A-Za-z_][\w.]*\s+or\s+("[^"]*"|'[^']*')""", line.split("--")[0]):
            report(f, n, "concat-or", "'..' binds tighter than 'or': wrap '(x or default)' in parentheses")

# 5. JSON parses (the game allows // comment lines) and has no duplicate keys
def no_dupes(pairs):
    dup = [k for k, c in collections.Counter(k for k, _ in pairs).items() if c > 1]
    if dup:
        raise ValueError(f"duplicate keys {dup}")
    return dict(pairs)

def load_json(f):
    return json.loads(re.sub(r"(?m)^\s*//.*$", "", read(f)), object_pairs_hook=no_dupes)

for f in sorted(root.glob("**/*.json")):
    if {".github", "node_modules", ".git"} & set(f.relative_to(root).parts):
        continue
    try:
        load_json(f)
    except ValueError as e:
        report(f, getattr(e, "lineno", 0), "json", getattr(e, "msg", str(e)))

# 6. translations keep the same {{placeholders}} as en-US (missing keys are not an error)
def flat(o, prefix=""):
    if isinstance(o, dict):
        for k, v in o.items():
            yield from flat(v, f"{prefix}.{k}" if prefix else k)
    else:
        yield prefix, o

def placeholders(v):
    return sorted(re.findall(r"\{\{\s*(.*?)\s*\}\}", str(v)))

trans = root / "locales" / "translations"
for f in sorted(trans.glob("*/**/*.json")):
    parts = f.relative_to(trans).parts
    base = trans / "en-US" / pathlib.Path(*parts[1:])
    if parts[0] == "en-US" or not base.exists():
        continue
    try:
        en, other = dict(flat(load_json(base))), dict(flat(load_json(f)))
    except ValueError:
        continue  # already reported above
    for k in sorted(en.keys() & other.keys()):
        if placeholders(en[k]) != placeholders(other[k]):
            report(f, 0, "placeholder", f"{k}: placeholders differ from en-US")

print("\n".join(found))
sys.exit(10 if found else 0)

#!/usr/bin/env python3
"""Check the engine names in .luacheckrc against a locally installed BeamNG.drive.
Run by hand after a game update or when adding a name; CI does not run it (it has no game).
Reads the game's Lua and prints names only.

Usage: python verify_globals.py "<path to the BeamNG.drive install folder>"
Also lists calls to game extension functions that the extension does not export.
Exit 0 = nothing missing, 10 = something is."""
import pathlib, re, sys

root = pathlib.Path(__file__).resolve().parents[2]
game = pathlib.Path(sys.argv[1]) if len(sys.argv) == 2 else None
if not game or not (game / "lua" / "ge").is_dir() or not (game / "lua" / "vehicle").is_dir():
    sys.exit(__doc__)

rc = (root / ".luacheckrc").read_text("utf-8")

def names(table):
    body = re.search(rf"local {table} = \{{(.*?)\}}", rc, re.S)
    if not body:
        sys.exit(f".luacheckrc has no table {table}")
    return sorted(set(re.findall(r'"(\w+)"', re.sub(r"--[^\n]*", "", body[1]))))

def sources(*folders):
    for folder in folders:
        for f in (game / "lua" / folder).rglob("*.lua"):
            yield f.relative_to(game / "lua").as_posix(), f.read_text("utf-8", errors="replace")

shared = [d.name for d in (game / "lua").iterdir() if d.is_dir() and d.name not in ("ge", "vehicle")]
missing = 0
for vm, folder, tables in (("GE", "ge", ("engineGE", "engineGEmutable")), ("VE", "vehicle", ("engineVE", "engineVEmutable"))):
    files = dict(sources(folder, *shared))
    text = re.sub(r"--[^\n]*", "", "\n".join(files.values()))
    # every extension file becomes a global named after its path: core/vehicles.lua -> core_vehicles
    modules = {p.split("/extensions/", 1)[1][:-4].replace("/", "_") for p in files if "/extensions/" in p}
    modules |= {pathlib.PurePosixPath(p).stem for p in files if p.startswith("vehicle/")} if vm == "VE" else set()
    used_only, not_found = [], []
    wanted = sorted({n for t in tables for n in names(t)})
    for n in wanted:
        defined = n in modules or re.search(
            rf"""(?m)^(?:function\s+{n}\s*\(|{n}\s*=[^=]|(?:[\w]+\s*,\s*)+{n}\s*[,=])|\b_G\.{n}\s*=[^=]|rawset\(\s*_G\s*,\s*["']{n}["']""", text)
        if not defined:
            (used_only if re.search(rf"(?<![\w.:]){n}\b", text) else not_found).append(n)
    print(f"{vm}: {len(wanted)} names, {len(wanted) - len(used_only) - len(not_found)} defined in the game's Lua, "
          f"{len(used_only)} only used by it (provided by the engine), {len(not_found)} not found")
    print("  used only:", ", ".join(used_only) or "-")
    print("  NOT FOUND:", ", ".join(not_found) or "-")
    missing += len(not_found)

# Functions the mod calls on game extensions, checked against what each extension exports.
exports = {}
for path, body in sources("ge"):
    if path.startswith("ge/extensions/"):
        exports[path[len("ge/extensions/"):-4].replace("/", "_")] = (
            set(re.findall(r"\bM\.(\w+)\s*=", body)) | set(re.findall(r"function\s+M[.:](\w+)", body))
            | set(re.findall(r"""\bM\[["'](\w+)["']\]\s*=""", body)))
own = {f.relative_to(root / "lua/ge/extensions").as_posix()[:-4].replace("/", "_") for f in (root / "lua/ge/extensions").rglob("*.lua")}
calls, checked = {}, 0
for f in sorted([*root.glob("lua/**/*.lua"), *root.glob("ui/**/*.js"), *root.glob("ui/**/*.vue")]):
    if "lib" in f.parts:
        continue
    for n, line in enumerate(f.read_text("utf-8", errors="replace").split("\n"), 1):
        code = line.split("--")[0] if f.suffix == ".lua" else line
        for mod, fn in re.findall(r"(?:(?<![\w.])|(?<=\bextensions\.))([a-z]+_\w+)\s*[.:]\s*([A-Za-z_]\w*)\s*\(", code):
            if mod not in exports or mod in own:
                continue
            checked += 1
            if fn not in exports[mod]:
                calls.setdefault(f"{mod}.{fn}", []).append(f"{f.relative_to(root).as_posix()}:{n}")
print(f"Game extension functions the mod calls that the extension does not export: {len(calls)} (of {checked} calls checked)")
for name, where in sorted(calls.items()):
    print(f"  {name}  ({', '.join(where[:3])})")
missing += len(calls)
sys.exit(10 if missing else 0)

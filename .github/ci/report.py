#!/usr/bin/env python3
"""Turns ratchet.py's findings into a report and puts it on the pull request.

  report.py render FINDINGS_JSON             print the report as Markdown
  report.py post FINDINGS_JSON OWNER/REPO    create or update the report comment on the PR

`post` runs with a token that can comment, so it treats FINDINGS_JSON as untrusted: the PR
being checked controls its contents. It reads HEAD_OWNER, HEAD_REPO, HEAD_BRANCH, HEAD_SHA
and RUN_URL from the environment; these come from GitHub, not from the PR."""
import json, os, pathlib, re, subprocess, sys, urllib.parse

MARKER = "<!-- beammp-lint-report -->"
CHECKS = {"custom": "BeamMP checks", "luacheck": "luacheck", "eslint": "ESLint", "actionlint": "actionlint"}
MAX_NEW = 30
MAX_EXISTING = 60
MAX_TABLE = 28_000  # characters per table; GitHub rejects comments over 65,536

def code(text, limit=200):
    """Text from the PR, shown inert: a code span cannot hold links, HTML or @mentions."""
    text = re.sub(r"[\x00-\x1f\x7f`|]+", " ", str(text)).strip()[:limit]
    return f"`{text or ' '}`"

def render(path, repo=None, sha=None, run_url=None):
    try:
        data = json.loads(pathlib.Path(path).read_text("utf-8"))
        counts = [(name, int(data["checks"][key]["total"]), int(data["checks"][key]["new"])) for key, name in CHECKS.items()]
        new, existing = [[(str(f["check"]), str(f["path"]), int(f["line"]), str(f["rule"]), str(f["message"]))
                          for f in data.get(key, [])] for key in ("new", "existing")]
    except (OSError, ValueError, KeyError, TypeError):
        return "\n".join(["## Lint report", "", "**The checks did not finish**, so there are no results. See the run log."]
                         + ([f"", f"[Run log]({run_url})"] if run_url else []))

    total = sum(n for _, _, n in counts)
    out = ["## Lint report", "",
           f"**{total} new problem(s) in this change.**" if total else "**No new problems in this change.**", "",
           "| Check | New here | Already on the base |", "|---|---:|---:|"]
    out += [f"| {name} | {n} | {max(all_ - n, 0)} |" for name, all_, n in counts]
    def details(findings, limit):
        rows = ["| File | Line | What is wrong | Check |", "|---|---:|---|---|"]
        size = shown = 0
        for check, p, line, rule, message in findings[:limit]:
            number = str(line) if line > 0 else ""
            if number and repo and sha and re.fullmatch(r"[\w./ -]+", p) and ".." not in p:
                number = f"[{line}](https://github.com/{repo}/blob/{sha}/{urllib.parse.quote(p)}#L{line})"
            row = f"| {code(p)} | {number} | {code(message)} | {code(f'{CHECKS.get(check, check)}: {rule}', 80)} |"
            size += len(row) + 1
            if size > MAX_TABLE:
                break
            rows.append(row)
            shown += 1
        if len(findings) > shown:
            rows += ["", f"And {len(findings) - shown} more, in the run log."]
        return rows

    if new:
        out += ["", "### New problems", ""] + details(new, MAX_NEW)
    if existing:
        out += ["", "<details>", f"<summary>Already on the base ({len(existing)}), not caused by this change</summary>", ""]
        out += details(existing, MAX_EXISTING) + ["", "</details>"]
    footer = ([f"Checked {code(sha[:8])}."] if sha else []) + ([f"[Run log]({run_url})"] if run_url else [])
    out += ["", "Checked without the game: this does not show that the mod loads or works in it. " + " ".join(footer)]
    return "\n".join(out)

def gh(*args, body=None):
    r = subprocess.run(["gh", "api", *args], input=None if body is None else json.dumps({"body": body}),
                       capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        sys.exit(f"gh api failed: {r.stderr.strip()}")
    return r.stdout

def post(findings, repo):
    env = os.environ
    sha = env["HEAD_SHA"]
    # Find the PR from the event's own data. A number taken from the artifact could point anywhere.
    query = urllib.parse.urlencode({"state": "open", "head": f"{env['HEAD_OWNER']}:{env['HEAD_BRANCH']}", "per_page": 100})
    pulls = [p["number"] for p in json.loads(gh(f"repos/{repo}/pulls?{query}")) if p["head"]["sha"] == sha]
    if not pulls:
        print("No open PR at this commit (closed, or a newer push): nothing to post.")
        return
    body = MARKER + "\n" + render(findings, env["HEAD_REPO"], sha, env.get("RUN_URL"))
    for number in pulls:
        comments = json.loads("[" + gh(f"repos/{repo}/issues/{number}/comments", "--paginate", "--jq", ".[]").strip().replace("\n", ",") + "]")
        mine = [c["id"] for c in comments if c["user"]["login"] == "github-actions[bot]" and c["body"].startswith(MARKER)]
        if mine:
            gh("-X", "PATCH", f"repos/{repo}/issues/comments/{mine[0]}", "--input", "-", body=body)
        else:
            gh("-X", "POST", f"repos/{repo}/issues/{number}/comments", "--input", "-", body=body)
        print(f"Report {'updated' if mine else 'added'} on PR {number}.")

if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "render":
        print(render(sys.argv[2], run_url=os.environ.get("RUN_URL")))
    elif len(sys.argv) == 4 and sys.argv[1] == "post":
        post(sys.argv[2], sys.argv[3])
    else:
        sys.exit(__doc__)

"""Check that this repository holds no game data, no build output and no personal details.

Run from anywhere: python -I tools/check_repo.py   (exit 1 on any problem, with one line per problem)

It checks every file git would commit (tracked + untracked, not ignored; every file when git is missing):
  * no game data or build output by extension (disc images, packs, audio, pictures, archives, executables);
  * no file over 300 KB (tomba_behaviour.lua: 400 KB, and no line over 200 bytes);
  * no email address, no user-profile or local workspace path;
  * none of the words in tools/check_repo.local.txt (one per line; git-ignored, so the list itself
    is never published: put real names, handles and hostnames there);
  * every commit author/committer email is a GitHub noreply address.
It does not check file contents for game data beyond the extension and size rules.
"""
import os
import re
import subprocess
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
MAX_BYTES = 300 * 1024
# tomba_behaviour.lua alone may be larger (306 KB on 2026-12-19, a third of it comments). In exchange none of its lines may
# be long: the limit is there to catch game data pasted into a source file, and that comes as long lines (longest now 167).
BIG_SCRIPT, BIG_SCRIPT_BYTES, BIG_SCRIPT_LINE = "tomba_behaviour.lua", 400 * 1024, 200
# Game data, built packs and binaries: none belong in the repo (they come from the player's own copies).
FORBIDDEN_EXTENSIONS = {
    ".hodmod", ".hodmusic", ".car", ".pak", ".bin", ".cue", ".iso", ".chd", ".img", ".gam", ".tim",
    ".wav", ".mp3", ".ogg", ".xma", ".xwb", ".xsb", ".xgs", ".mp4", ".png", ".bmp", ".jpg", ".gif",
    ".zip", ".7z", ".rar", ".exe", ".dll", ".pdb", ".opd", ".csr", ".col", ".dat", ".xex", ".stfs",
}
TEXT_PATTERNS = [
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "email address"),
    (re.compile(r"[A-Za-z]:[\\/]+Users[\\/]+", re.I), "user profile path"),
    (re.compile(r"[A-Za-z]:[\\/]+Projects[\\/]+", re.I), "local workspace path"),
]
ALLOWED_EMAIL = re.compile(r"@users\.noreply\.github\.com$|^noreply@anthropic\.com$", re.I)

def repo_files():
    try:
        out = subprocess.run(["git", "-C", REPO, "ls-files", "-co", "--exclude-standard", "-z"],
                             capture_output=True, check=True).stdout
        return [p for p in out.decode("utf-8").split("\0") if p]
    except (OSError, subprocess.CalledProcessError):
        files = []
        for base, dirs, names in os.walk(REPO):
            dirs[:] = [d for d in dirs if d != ".git"]
            files += [os.path.relpath(os.path.join(base, n), REPO).replace("\\", "/") for n in names]
        return files

def local_words():
    path = os.path.join(REPO, "tools", "check_repo.local.txt")
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8") as f:
        return [w.strip().lower() for w in f if w.strip() and not w.startswith("#")]

def main():
    problems = []
    words = local_words()
    for rel in repo_files():
        if rel == "tools/check_repo.local.txt":
            continue
        path = os.path.join(REPO, rel)
        if os.path.splitext(rel)[1].lower() in FORBIDDEN_EXTENSIONS:
            problems.append("%s: game data / binary file type" % rel)
            continue
        size = os.path.getsize(path)
        big_script = os.path.basename(path) == BIG_SCRIPT
        limit = BIG_SCRIPT_BYTES if big_script else MAX_BYTES
        if size > limit:
            problems.append("%s: %d KB, over the %d KB limit" % (rel, size // 1024, limit // 1024))
            continue
        text = open(path, "rb").read().decode("utf-8", "replace")
        if big_script and any(len(line.encode("utf-8")) > BIG_SCRIPT_LINE for line in text.splitlines()):
            problems.append("%s: a line over %d bytes: data in the script?" % (rel, BIG_SCRIPT_LINE))
        for pattern, what in TEXT_PATTERNS:
            for m in pattern.finditer(text):
                if what == "email address" and ALLOWED_EMAIL.search(m.group(0)):
                    continue
                problems.append("%s: %s '%s'" % (rel, what, m.group(0)))
        low = text.lower()
        problems += ["%s: listed personal word #%d" % (rel, i + 1) for i, w in enumerate(words) if w in low]
    try:
        log = subprocess.run(["git", "-C", REPO, "log", "--all", "--format=%ae%n%ce"],
                             capture_output=True, text=True).stdout.split()
        problems += ["commit email '%s' is not a noreply address" % e for e in sorted(set(log))
                     if not ALLOWED_EMAIL.search(e)]
    except OSError:
        pass
    for p in problems:
        print("PROBLEM", p)
    print("check_repo: %d problem(s)" % len(problems))
    return 1 if problems else 0

if __name__ == "__main__":
    sys.exit(main())

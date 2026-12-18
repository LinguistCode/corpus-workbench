# SPDX-License-Identifier: GPL-3.0-or-later
"""Stand-in for unitok in tests: passes markup lines through, splits text at spaces and
punctuation and marks tokens not preceded by a space with <g/>. Not the real unitok."""
import re
import sys

TOKEN = re.compile(r"&lt;|&gt;|\w+(?:['’]\w+)*['’]?|[^\w\s]")
sys.stdin.reconfigure(encoding="utf-8")
sys.stdout.reconfigure(encoding="utf-8", newline="\n")
assert sys.argv[1:3] == ["--trim", "100"] and sys.argv[3].endswith(".py"), sys.argv
for line in sys.stdin:
    line = line.rstrip("\n")
    if re.match(r"^</?\w+[^>]*>$", line):
        print(line)
        continue
    end = None
    for m in TOKEN.finditer(line):
        if end is not None and m.start() == end:
            print("<g/>")
        print(m.group())
        end = m.end()

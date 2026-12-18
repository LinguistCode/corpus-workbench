# SPDX-License-Identifier: GPL-3.0-or-later
"""Stand-in for uninorm in tests: copies its input."""
import sys
sys.stdout.buffer.write(sys.stdin.buffer.read())

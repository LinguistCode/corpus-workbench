"""Stand-in for uninorm in tests: copies its input."""
import sys
sys.stdout.buffer.write(sys.stdin.buffer.read())

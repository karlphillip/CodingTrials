import json
import os
import sys

sys.path.insert(0, os.getcwd())
from probe import solve

for line in sys.stdin:
    row = solve(*json.loads(line))
    if type(row) is not list or any(type(v) not in (int, float) for v in row):
        raise TypeError("expected a flat list of Python numbers")
    print(len(row), *row)

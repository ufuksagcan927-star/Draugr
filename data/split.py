"""pairs.jsonl → train / val / test (yıldız kimliğinin özetine göre sabit %90 / %5 / %5).

  python data/split.py out/pairs.jsonl out/
"""
import hashlib
import sys
from pathlib import Path

src, out = Path(sys.argv[1]), Path(sys.argv[2])
files = {k: open(out / f"{k}.jsonl", "w", encoding="utf-8") for k in ("train", "val", "test")}
count = dict.fromkeys(files, 0)
for line in open(src, encoding="utf-8"):
    if not line.strip():
        continue
    sid = line.split('"id":"', 1)[1].split('"', 1)[0]
    h = int(hashlib.sha1(sid.encode()).hexdigest()[:8], 16) % 100
    k = "test" if h < 5 else "val" if h < 10 else "train"
    files[k].write(line)
    count[k] += 1
print(count)

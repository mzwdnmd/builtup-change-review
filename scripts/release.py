import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from bcr.pipeline import run, viewer  # noqa: E402
from bcr.sources import bundled  # noqa: E402

dest = Path(sys.argv[1])
dest.mkdir(exist_ok=False)
cases = []
for key, opts in [
    ("austin", {}),
    ("aurora", dict(city="aurora")),
    ("austin-open", dict(open_space=True)),
    ("aurora-open", dict(city="aurora", open_space=True)),
    ("austin-prior", dict(years=(2021, 2022, 2023))),
]:
    c = run(bundled(**opts), dest / key)
    print(key, c["m"]["summary"], flush=True)
    cases.append(c)
viewer(cases, dest / "Builtup_Review_1.0.html")

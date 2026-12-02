"""Compare rerun grids, example design, and independent objectives against the manuscript data."""
import csv
import json
from pathlib import Path


def load(folder, name):
    return json.loads((Path(folder) / name).read_text(encoding="utf-8-sig"))


for name in ("instances.csv", "weighted.csv"):
    with (Path("results") / name).open(newline="", encoding="utf-8") as old, (Path("rerun") / name).open(newline="", encoding="utf-8") as new:
        if list(csv.reader(old)) != list(csv.reader(new)):
            raise ValueError(f"Changed entries in {name}")
    print(f"Every row in {name} matches.")

for name in ("example15.json", "summary.json"):
    old, new = load("results", name), load("rerun", name)
    if name == "summary.json":
        for key in ("python", "numpy", "scipy"):
            print(key, new.pop(key))
            old.pop(key)
    if old != new:
        raise ValueError(f"Changed scientific data in {name}")

old, new = load(".", "checks.json"), load("rerun", "independent.json")
for data in (old, new):
    for key in ("python", "ortools"):
        data.pop(key)
    for case in data["additional"]["targeted_instances"]:
        # Several different multiplicity vectors can attain the same certified optimum.
        case.pop("counts_by_width")
if old != new:
    raise ValueError("Independent objective values or decoding counts changed")
print("Full grids, example design, independent optima and decoding counts agree.")

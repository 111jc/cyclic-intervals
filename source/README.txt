Correctness audit and revised manuscript
2 December 2026

The reviewed original is identified by the SHA-256 digest of its PDF:
db80ff6a54baacb107fc348604db8850d4d4ff898c8296b6848dd74724337689

cyclic-correctness-review-zh.pdf describes the findings in Chinese.
cyclic-interval-search-reviewed.pdf and its .tex file give the revised paper.
The original/ directory contains the exact prior paper and its LaTeX source.
The revision distinguishes the cost of a minimum-size design from the minimum
cost over all designs. It corrects the price-tier label in the numerical table,
states the input assumptions for the linear-time decoding algorithm, and gives
a boundary example for the saving bound. The statements of the two main
theorems and their numerical optima are the same as in the reviewed original.

The results/ directory and verify.py are the original experiment files. They
were reproduced with the command below. The two CSV files and the two JSON
files were compared byte for byte with the original archive. The reported
Python, NumPy and SciPy versions appear in results/summary.json.

    python -m pip install numpy scipy
    python verify.py verify --output rerun

independent_check.py uses OR-Tools CP-SAT rather than the original SciPy/HiGHS
optimizer. It reads case inputs from the supplied ZIP, builds interval and
target masks, minimizes the objective before comparing with recorded answers,
and requires OPTIMAL status. The two parameter grids are also enumerated anew
and checked for complete coverage. It can read either this audit ZIP or the
original cyclic-interval-research.zip. From an extracted copy of the audit ZIP:

    uv run independent_check.py /path/to/cyclic-interval-audit.zip checks-new.json

Alternatively, install ortools==9.15.6755 in a Python 3.10+ environment and
replace "uv run" with "python". Retain the original ZIP file used as input.
The audit performs no network calls. On first use, uv may download the solver.

checks.json contains the independent audit outcome. There are 1,998 unit-cost
and 3,404 priced rows, 30 selected edge or representative cases, 8 paired
optimizations for known block lengths, and 20,535 checks of the full-layer
distance formula. The 30 selected cases include deliberate rechecks. A fixed
count in a case means optimization was subject to that exact query count.
Numerical optima are reproducible. Among tied optima a solver may return a
different distribution of probes by width. There are 384 single-flip-or-clean
and 4,048 two-erasure decoding cases for the 15-site design.

To typeset the revised paper:

    tectonic cyclic-interval-search-reviewed.tex

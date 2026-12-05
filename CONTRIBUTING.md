# Contributing to PARETİZ

Bug reports, method questions and merge requests are welcome on the issue tracker.

## Development setup

```bash
python -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
python -m pip install -e ".[test,docs]"
python -m pytest
```

The suite runs without the study data. Tests that read it are listed in
`platform/tests/conftest.py` and are skipped, with the reason, when the inputs are missing; set
`PARETIZ_REQUIRE_STUDY_DATA=1` to turn a missing input into an error on a machine that has them.

## Rules a change must keep

1. **One evaluator.** NSGA-II, the exact references, the baselines and the platform use
   `paretiz_core.evaluator.Evaluator`. A new search method or tool calls it; it does not
   re-implement the allocation.
2. **Network costs only.** `build_instance` refuses any `cost_source` other than `network`. Do not
   add a Euclidean fallback.
3. **Missing is not zero.** A value that cannot be computed is `null`/`NaN` and is shown as
   "no data"; it is never filled with zero or an average.
4. **No single winner.** The platform describes, compares and filters Pareto solutions. It does not
   rank them into one recommendation.
5. **Honest labels.** Only HiGHS status 0 is written as "optimal"; NSGA-II fronts are heuristic
   approximations; platform calculations carry `status: exploratory`.
6. **Tests first.** New behaviour comes with tests on synthetic or hand-computed inputs. Tests must
   not depend on private data unless they are added to the guarded list in `conftest.py`.

## Documentation

The site is built with MkDocs: `python -m pip install -e ".[docs]"`, then `mkdocs serve`.
CI builds it with `mkdocs build --strict` and publishes it from `main`.

## Merge requests

Keep one topic per merge request, add a line to `CHANGELOG.md` under *Unreleased*, and run
`ruff check src tests platform` and the test suite before pushing.

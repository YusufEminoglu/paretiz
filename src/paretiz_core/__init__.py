"""paretiz_core -- the single optimisation engine behind the thesis and PARETİZ.

"One engine, two faces": every thesis number and every PARETİZ result comes
from versioned runs of this package.  The package never imports platform or
API code.

Modules
-------
runtime      low-priority process setup and thread caps (call first in long runs)
contract     canonical in-memory problem instance + validation (no Euclidean,
             no NaN/inf, no negative costs)
adapters     input loaders behind one interface (Paper-01 now, data contract v2 later)
evaluator    the common evaluation policy: capacity-constrained lexicographic
             min-cost allocation -> objectives U, C, R, Q
exact        HiGHS MILP references: fixed-portfolio MIP, payoff matrix,
             AUGMECON2, exhaustive exact enumeration for reduced instances
baselines    capacitated MCLP / p-median / p-center on the same OD/capacity data
nsga2        NSGA-II portfolio search (pymoo) with budget repair
metrics      HV, IGD+, additive epsilon, coverage, Jaccard, selection frequency
manifest     run manifest + platform output contract
gates        spec section 7 research-readiness gates
"""

__version__ = "1.0.0"
ENGINE_NAME = "paretiz_core"

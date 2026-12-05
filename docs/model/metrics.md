# Quality metrics

Fronts are compared in a fixed normalised space. The ideal and nadir points come from the exact
reference (or, on full-size instances, from a payoff-bound box fixed before the run), and the
hypervolume reference point is 1.1 in every normalised objective:

$$
\hat f=\frac{f-f^{\text{ideal}}}{f^{\text{nadir}}-f^{\text{ideal}}},\qquad
HV(S)=\lambda\Big(\bigcup_{s\in S}[\hat f(s),\,r]\Big),\quad r=(1.1,\dots,1.1).
$$

Against the exact reference set \(Z\):

$$
IGD^{+}(S,Z)=\frac{1}{|Z|}\sum_{z\in Z}\min_{s\in S}\Big(\sum_m\max\{\hat f_m(s)-\hat z_m,0\}^2\Big)^{1/2},
\qquad
\varepsilon_{+}(S,Z)=\max_{z\in Z}\min_{s\in S}\max_m\big(\hat f_m(s)-\hat z_m\big).
$$

`metrics.quality_report` also gives the hypervolume ratio to the reference, coverage in both
directions, the share of reference points recovered and the feasibility rate.

## Stability

$$
\pi_k=\frac{1}{|S|}\sum_{s\in S}y_k^{(s)},\qquad J(a,b)=\frac{|a\cap b|}{|a\cup b|}
$$

The selection frequency \(\pi_k\) of each candidate in the front, its frequency across seeds and the
mean pairwise Jaccard similarity of portfolios describe how stable the selected interventions are.
They are reported for every run and read by the platform's robustness tools.

| Function | Returns |
|---|---|
| `metrics.hypervolume` | normalised hypervolume (pymoo) |
| `metrics.igd_plus`, `metrics.additive_epsilon` | distance to the reference set |
| `metrics.coverage`, `metrics.reference_recovery` | dominance coverage, recovered reference points |
| `metrics.selection_frequency`, `metrics.mean_pairwise_jaccard` | stability of the portfolios |
| `metrics.nondominated_mask`, `metrics.is_dominance_clean` | dominance filtering and checks |

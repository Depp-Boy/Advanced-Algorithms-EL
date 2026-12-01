# Greedy Baseline, Evaluation Methodology, and Experimental Comparison

> **Author Role:** Baseline Algorithm, Evaluation, and Documentation (Surya)
>
> **Data & Validation Notice:** All experiments reported in this document use the project's illustrative/simulated 4-location, 12-month sample datasets (`data/locations.csv`, `data/flowering_calendar.csv`, `data/travel_matrix.csv`, and `data/travel_matrix_road.csv`). These results demonstrate algorithmic behavior in a small prototype and do **not** represent field-tested beekeeping recommendations or real-world performance benchmarks.

---

## 1. Problem Formulation

### 1.1 Seasonal Apiary Location Planning Problem
Migratory beekeeping involves relocating a managed honeybee colony (or apiary group) across candidate sites over a 12-month annual cycle so that the colony stays near abundant nectar and pollen sources while avoiding excessive relocation stress and travel cost.

In our prototype, we model a single managed colony across a discrete planning horizon of $M = 12$ months, $\mathcal{M} = \{1, 2, \dots, 12\}$, and a finite set of $L$ candidate apiary locations, $\mathcal{L} = \{l_1, l_2, \dots, l_L\}$. For each month $m \in \mathcal{M}$, the planner selects one location $l_m \in \mathcal{L}$, forming a seasonal schedule:

$$\pi = (l_1, l_2, \dots, l_{12})$$

### 1.2 Input Data and Features
Both the Greedy baseline (`baseline.py`) and the Dynamic Programming optimizer (`optimizer.py`) operate on the same standardized inputs:

1. **Candidate Locations (`data/locations.csv`):** Contains `location_id`, `name`, geographic coordinates (`latitude`, `longitude`), and three normalized site quality scores in $[0, 1]$ (`climate_score`, `landcover_score`, `accessibility_score`).
2. **Site Suitability Scores ($S(l) \in [0, 1]$, via `suitability.py`):** Computed by `calculate_suitability()` using Weighted Linear Combination (equal default weights of $1/3$ each). On the 4-site sample data: `LOC_01 = 0.8100`, `LOC_02 = 0.8033`, `LOC_03 = 0.7867`, `LOC_04 = 0.7733`.
3. **Monthly Forage Calendar (`data/flowering_calendar.csv`):** Provides the seasonal forage availability score $F(m, l) \in [0, 1]$ for every `(location_id, month)` pair across months $1$ to $12$.
4. **Travel Distance Matrix (`data/travel_matrix.csv`, `data/travel_matrix_road.csv`):** Square $L \times L$ matrix $d(i, j) \ge 0$ (in kilometres, with $d(i, i) = 0$) representing the travel distance from origin site $i$ to destination site $j$.

### 1.3 Objective Function and Transition Cost
Each month $m$ at location $l$ earns a **monthly reward** $R(m, l)$ combining forage and suitability:

$$R(m, l) = \alpha \cdot F(m, l) + \beta \cdot S(l)$$

Both `baseline.py` and `optimizer.py` enforce $\alpha \ge 0$, $\beta \ge 0$, and $\alpha + \beta = 1.0$ (within $10^{-9}$ tolerance), using $\alpha = 0.6$ and $\beta = 0.4$ as the default weights.

Moving from previous-month location $i$ to current-month location $j$ incurs a **transition cost** $C(i, j)$:

$$C(i, j) = \begin{cases} 0 & \text{if } i = j \text{ (or before Month 1 if no } l_0 \text{ is given)} \\ \lambda_{\text{distance}} \cdot \tilde{d}(i, j) + \lambda_{\text{migration}} & \text{if } i \neq j \end{cases}$$

where $\tilde{d}(i, j) = d(i, j) / D_{\max}$ (with $D_{\max} = \max_{u, v \in \mathcal{L}} d(u, v)$, or $\tilde{d} = 0$ if $D_{\max} = 0$), $\lambda_{\text{distance}} = 0.2$ penalizes normalized travel distance, and $\lambda_{\text{migration}} = 0.1$ models the fixed labor and colony stress of relocating.

The total schedule objective score $J(\pi)$ is:

$$J(\pi) = \sum_{m=1}^{M} R(m, l_m) - \sum_{m=2}^{M} C(l_{m-1}, l_m)$$

*(If an optional starting site $l_0$ before Month 1 is supplied, the initial transition cost $C(l_0, l_1)$ is also subtracted, so the second sum runs over $m = 1 \dots M$.)*

---

## 2. Greedy Baseline Algorithm

### 2.1 How Greedy Selects Locations Month by Month
The Greedy baseline in `baseline.py` (`greedy_baseline()`) serves as a simple, explainable benchmark for comparison against Dynamic Programming. Rather than optimizing all 12 months jointly, Greedy processes months chronologically ($m = 1, 2, \dots, 12$) and selects the single site that maximizes the **immediate net score** for the current month alone:

$$\text{NetScore}(m, l \mid l_{\text{prev}}) = R(m, l) - C(l_{\text{prev}}, l)$$

- **Influence of Suitability & Forage:** `calculate_location_score()` combines $F(m, l)$ (default 60% weight) and $S(l)$ (default 40% weight) into $R(m, l)$.
- **Influence of Travel Cost:** `calculate_travel_cost()` looks up the directional distance $d(l_{\text{prev}}, l)$ (supporting asymmetric road matrices), normalizes by $D_{\max}$, and adds $\lambda_{\text{migration}}$ whenever $l \neq l_{\text{prev}}$. As a result, Greedy does **not** blindly chase the highest forage site if the travel penalty outweighs the immediate reward gain.
- **Deterministic Tie-Breaking:** If two candidates tie within $10^{-12}$, Greedy prefers staying at $l_{\text{prev}}$ to avoid unnecessary moves, and otherwise chooses the lexicographically smaller `location_id`.

### 2.2 Pseudocode

```text
ALGORITHM GreedyBaseline(S, F, d, alpha, beta, lambda_dist, lambda_mig, l_0)
  1. D_max <- max entry in distance matrix d
  2. prev_loc <- l_0            // None if no initial location is given
  3. schedule <- empty list
  4. FOR m = 1 TO 12 DO
  5.     best_loc <- None
  6.     best_net <- -infinity
  7.     FOR each candidate location l in sorted(L) DO
  8.         IF l violates active movement restrictions THEN CONTINUE
  9.         reward <- alpha * F[m, l] + beta * S[l]
 10.         IF prev_loc is None OR prev_loc == l THEN
 11.             cost <- 0
 12.         ELSE
 13.             norm_dist <- d[prev_loc, l] / D_max  (0 if D_max == 0)
 14.             cost <- lambda_dist * norm_dist + lambda_mig
 15.         END IF
 16.         net_score <- reward - cost
 17.         IF net_score > best_net (using tie-break: stay > alphabetical ID) THEN
 18.             best_net <- net_score
 19.             best_loc <- l
 20.         END IF
 21.     END FOR
 22.     Append (m, best_loc, reward, cost) to schedule
 23.     prev_loc <- best_loc
 24. END FOR
 25. RETURN schedule, summary_metrics
```

**Time Complexity:** $O(M \cdot L)$ (after validating the $L \times L$ matrix), because each of the $M$ months scans $L$ candidates once.

### 2.3 Role as a Baseline and Key Limitation
Greedy provides a realistic reference point because it mimics short-term decision-making: each month, ask *"Is moving right now worth the travel cost this month?"* Its core limitation is **myopia**—making locally optimal single-month decisions without considering future months. If relocating incurs a short-term penalty in month $m$ that unlocks higher blooms over months $m, m+1, m+2$, Greedy may reject the move in month $m$ and achieve a lower annual objective score.

---

## 3. Evaluation Methodology

### 3.1 Controlled Comparison Design
To ensure a fair comparison, `evaluation.py` (`compare_algorithms()`) evaluates both `greedy_baseline()` (`baseline.py`) and Arya's `optimize_apiary_schedule()` (`optimizer.py`) using:
- Identical `suitability_df` from Mansi's `calculate_suitability()`,
- Identical `flowering_df` (`data/flowering_calendar.csv`),
- Identical `travel_matrix_df`,
- Identical scoring parameters ($\alpha = 0.6$, $\beta = 0.4$, $\lambda_{\text{distance}} = 0.2$, $\lambda_{\text{migration}} = 0.1$, `initial_location = None`, and no unconfigured hard movement limits).

### 3.2 Travel Matrix Scenarios Evaluated
We evaluate both algorithms under two distance datasets:
1. **Standard Sample Matrix (`data/travel_matrix.csv`):** Symmetric illustrative inter-site distance estimates (`72 km` to `215 km`).
2. **Directional Road Matrix (`data/travel_matrix_road.csv`):** Road-network distance estimates (`96.86 km` to `278.17 km`) generated via OSRM in `distance_matrix.py`, where outbound and return distances can differ ($d(i, j) \neq d(j, i)$). Both algorithms read `d[from_location, to_location]` directionally.

### 3.3 Evaluation Metrics
`evaluate_schedule()` recomputes every metric directly from the generated schedule and raw input tables:

| Metric | Definition / Purpose |
|---|---|
| **Total Monthly Reward** | $\sum_{m=1}^{12} R(m, l_m)$ — measures total forage and site quality captured. |
| **Total Transition Cost** | $\sum_{m=2}^{12} C(l_{m-1}, l_m)$ when `initial_location=None` (or $\sum_{m=1}^{12} C(l_{m-1}, l_m)$ including $C(l_0, l_1)$ when an `initial_location` $l_0$ is provided) — measures total normalized distance and relocation penalties. |
| **Total Objective Score** | $\text{Total Reward} - \text{Total Transition Cost}$ — primary optimization criterion. |
| **Total Travel Distance (km)** | $\sum_{m=2}^{12} d(l_{m-1}, l_m)$ when `initial_location=None` (or $\sum_{m=1}^{12} d(l_{m-1}, l_m)$ including $d(l_0, l_1)$ when an `initial_location` $l_0$ is provided) — total physical kilometres travelled across migrations. |
| **Number of Migrations** | Count of transitions where $l_m \neq l_{m-1}$ (colony relocations). |
| **Execution Time** | Wall-clock runtime measured via Python's `time.perf_counter()` (reported in seconds and milliseconds). |
| **Schedule Feasibility** | Boolean check (`check_schedule_feasibility()`) verifying non-empty structure, valid `location_id`s, integer months in `1..12` in chronological order, full 12-month completeness, valid non-negative travel distances matching `travel_matrix_df`, and any configured movement constraints. |

---

## 4. Results and Comparison

### 4.1 Overall Comparison Results (Simulated Sample Data)

From `results/algorithm_comparison.csv` (Standard Matrix) and `results/algorithm_comparison_road.csv` (Directional Road Matrix):

| Matrix Scenario | Algorithm | Total Reward | Transition Cost | Objective Score | Travel Distance (km) | Migrations | Exec Time (ms) | Feasible |
|---|---|---:|---:|---:|---:|---:|---:|---|
| **Standard** (`travel_matrix.csv`) | Greedy Baseline | `9.464000` | `0.425116` | `9.038884` | `242.0` | `2` | `7.7242` | `True` |
| **Standard** (`travel_matrix.csv`) | Dynamic Programming (DP) | `9.906000` | `0.558140` | `9.347860` | `385.0` | `2` | `7.7374` | `True` |
| **Road** (`travel_matrix_road.csv`) | Greedy Baseline | `9.464000` | `0.446087` | `9.017913` | `342.2688` | `2` | `4.8136` | `True` |
| **Road** (`travel_matrix_road.csv`) | Dynamic Programming (DP) | `9.906000` | `0.572516` | `9.333484` | `518.1126` | `2` | `7.8140` | `True` |

Visual summaries are saved in:
- `results/comparison_metrics.png` (objective score, travel distance, and migration count)
- `results/comparison_execution_time.png` (execution time on a dedicated millisecond scale)
- `results/monthly_trajectory.png` (cumulative score progression across Months 1–12)

### 4.2 Month-by-Month Schedule Findings
From `results/schedule_comparison_standard.csv` and `results/schedule_comparison_road.csv`, both algorithms follow the exact same location sequences under both distance matrices:

- **Months 1–4:** Both select `LOC_01` (`cumulative_score = 3.336000`).
- **Month 5 (First Divergence):**
  - **Greedy** stays at `LOC_01` (`0.6720` net reward, cumulative `4.008000`) because moving to `LOC_03` immediately costs `0.258140` (standard) or `0.276446` (road), giving a single-month net score below `0.6720`.
  - **DP** moves early to `LOC_03` (`170.0 km` standard / `245.4093 km` road), temporarily dipping below Greedy in cumulative score (`3.902527` vs. `4.008000` standard; `3.884221` vs. `4.008000` road).
- **Months 6–8:** Greedy moves to `LOC_03` in Month 6 (paying the same travel cost one month later), leaving DP ahead by `+0.152667` through Month 8.
- **Months 9–12 (Second Divergence):**
  - **DP** moves `LOC_03 -> LOC_04` in Month 9 (`215.0 km` standard / `272.7033 km` road), temporarily sitting `-0.068667` (standard) or `-0.064737` (road) behind Greedy's cumulative score before capturing `LOC_04`'s strong September–December forage (`0.87, 0.92, 0.84, 0.78`).
  - **Greedy** remains at `LOC_03` during Months 9–10 and shifts `LOC_03 -> LOC_02` in Month 11 (`72.0 km` standard / `96.8595 km` road).
  - By Month 12, DP finishes ahead by **`+0.308977`** on the standard matrix (`9.347860` vs. `9.038884`) and **`+0.315571`** on the road matrix (`9.333484` vs. `9.017913`).

### 4.3 Why DP Achieves a Higher Objective Score Despite Travelling Farther
Although DP travels farther (`385.0 km` vs. `242.0 km` standard; `518.1126 km` vs. `342.2688 km` road), it earns **`+0.442000` more total reward** (`9.906` vs. `9.464`) while paying only `+0.133024` (standard) or `+0.126429` (road) more in transition cost. Because DP evaluates all 12 months together via its $DP[m][l]$ recurrence, it willingly accepts a single-month transition penalty when multi-month forage gains over subsequent months outweigh that cost.

---

## 5. Discussion and Limitations

### 5.1 Greedy vs. DP Trade-Off
- **Greedy Baseline:** Simple to understand, runs in $O(M \cdot L)$ time, and in this sample dataset incurred lower travel distance (`242.0 km` / `342.27 km`) with the same number of migrations (`2`). However, its myopic per-month rule missed the higher-value multi-month schedule.
- **Dynamic Programming:** Runs in $O(M \cdot L^2)$ time. Because `optimize_apiary_schedule()` in `optimizer.py` initializes `DP[1][l]` across all candidate locations, exhaustively evaluates every valid predecessor location `prev_loc` for every `curr_loc` across Months $2 \dots M$, and backtracks from the maximum final state, it finds a globally optimal schedule for the stated Markovian objective. On larger location sets, DP performs $L$ times more transition checks per month than Greedy, though for typical regional apiary counts it remains very fast.

### 5.2 Prototype Scope and Limitations
1. **Simulated Small Dataset:** All numbers come from 4 fictional candidate locations and simulated forage/suitability scores in `data/`. Results validate software logic only and cannot be generalized as real-world ecological findings.
2. **Execution-Time Caveat:** Measured runtimes (`~4.8–7.8 ms`) are single-run prototype timings on $L = 4, M = 12$, which are dominated by Python/pandas overhead rather than asymptotic scaling and must not be treated as conclusive performance benchmarks.
3. **Single-Colony Formulation:** The model plans a single colony/apiary group rather than multi-colony fleet routing or hive capacity constraints.
4. **Simplified Ecological & Operational Factors:** Real-world factors such as microclimate fluctuations, pesticide exposure, water sources, carrying capacity, and vehicle logistics are not modeled in the objective function, and optional movement limits (`max_travel_distance`, `min_stay_months`, `max_migrations`) are disabled by default in the base prototype.
5. **No Field Validation:** Neither algorithm has been tested in field beekeeping trials.

### 5.3 Possible Future Improvements
- Evaluate scalability benchmarks across synthetic datasets of increasing size ($L = 10, 25, 50, 100$) averaged over multiple trials.
- Incorporate agreed domain constraints (such as maximum single-trip distance or minimum stay duration) into both the DP state/transitions and Greedy baseline.
- Replace simulated sample inputs with expert-verified regional floral calendars and multi-year climate datasets.

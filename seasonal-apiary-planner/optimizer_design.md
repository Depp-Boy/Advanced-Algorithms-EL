# Optimizer Design Document — Seasonal Apiary Planner

> **Stage 2 Deliverable:** Mathematical formulation, Dynamic Programming (DP) design, interface specification, hand-verifiable example, edge cases, and complexity analysis.
>
> **Data Notice:** All datasets currently stored under `data/` (`locations.csv`, `flowering_calendar.csv`, `travel_matrix.csv`) and the small worked example in Section 10 contain **illustrative sample / simulated values** created for design and testing. They are **not** verified apiary sites, measured environmental readings, or verified road distances.

---

## 1. Problem Formulation

### 1.1 Context & Inspected Project Inputs

The **Seasonal Apiary Planner** models a **single managed honeybee colony (or single managed apiary group)** over a discrete planning horizon of $M$ months (typically $M = 12$) across a finite set of $L$ candidate apiary locations:

$$\mathcal{L} = \{l_1, l_2, \dots, l_L\}, \qquad \mathcal{M} = \{1, 2, \dots, M\}$$

Inspection of the current repository confirms the shared input schemas (which must not be modified):

| Source File / Module | Available Fields | Role in the Model |
|---|---|---|
| `data/locations.csv` | `location_id`, `name`, `latitude`, `longitude`, `climate_score`, `landcover_score`, `accessibility_score` | Candidate locations and static environmental/access features (currently illustrative sample data) |
| `suitability.py` *(planned)* | Normalized `suitability_score` $\in [0, 1]$ per `location_id` | Provides static site suitability $S(l)$ (to be implemented separately) |
| `data/flowering_calendar.csv` | `location_id`, `month`, `forage_score` | Provides monthly floral forage availability $F(m, l) \in [0, 1]$ (currently simulated data) |
| `data/travel_matrix.csv` | Square matrix indexed by `location_id` | Provides inter-site distances $d(i, j) \ge 0$ in kilometres (currently illustrative estimates) |

> **Provisional Suitability Note:** Until `suitability.py` is implemented, standalone tests of the optimizer may compute a clearly documented provisional suitability score (for example, the equal-weight mean of `climate_score`, `landcover_score`, and `accessibility_score` from `locations.csv`), without modifying the shared CSV schema or files.

### 1.2 Decision Variables

We seek a seasonal schedule — an ordered sequence of $M$ locations:

$$\pi = (l_1, l_2, \dots, l_M), \qquad l_m \in \mathcal{L} \text{ for all } m \in \{1, \dots, M\}$$

where $l_m$ is the candidate location chosen for month $m$.

### 1.3 Planning Goals

A good schedule should:
1. Prefer locations with higher **monthly forage availability** $F(m, l)$.
2. Prefer locations with higher **overall site suitability** $S(l)$.
3. Penalize **long travel distances** when relocating between sites.
4. Avoid **excessive or frequent migrations** that stress the colony and add operational overhead.
5. Remain **feasible, globally optimal under the defined objective, and easy to explain**.

This prototype intentionally models a single colony / managed group rather than a multi-colony vehicle-routing problem.

---

## 2. Objective Function

We want to choose a sequence $\pi = (l_1, l_2, \dots, l_M)$ that **maximizes total monthly reward minus total transition cost**:

$$\max_{l_1, \dots, l_M \in \mathcal{L}} \; J(\pi) = \sum_{m=1}^{M} R(m, l_m) - \sum_{m=2}^{M} C(l_{m-1}, l_m)$$

If an optional **initial location** $l_0 \in \mathcal{L}$ (the colony's position immediately before Month 1) is supplied, an initial transition term $C(l_0, l_1)$ is included:

$$\max_{l_1, \dots, l_M \in \mathcal{L}} \; J(\pi \mid l_0) = \sum_{m=1}^{M} R(m, l_m) - \sum_{m=1}^{M} C(l_{m-1}, l_m)$$

Here:
- $R(m, l)$ is the **monthly reward** for placing the colony at location $l$ during month $m$.
- $C(i, j)$ is the **transition cost** for moving from location $i$ in month $m - 1$ to location $j$ in month $m$.

---

## 3. Explanation of Reward and Transition Cost

### 3.1 Monthly Reward Function $R(m, l)$

$$R(m, l) = \alpha \cdot F(m, l) + \beta \cdot S(l)$$

where:
- $F(m, l) \in [0, 1]$ is the monthly floral forage availability score at location $l$ in month $m$.
- $S(l) \in [0, 1]$ is the static site suitability score for location $l$.
- $\alpha \ge 0$ and $\beta \ge 0$ are configurable weights satisfying $\alpha + \beta = 1$.

Because $F(m, l) \in [0, 1]$, $S(l) \in [0, 1]$, and $\alpha + \beta = 1$, the monthly reward is guaranteed to lie in $[0, 1]$.

**Why both forage and suitability are required:**
- **Forage $F(m, l)$** captures *time-varying* nectar and pollen availability (bloom cycles change month to month). Relying on forage alone could send colonies to sites with poor climate, hostile land cover, or unusable road access.
- **Suitability $S(l)$** captures *persistent* site quality (climate favorability, supportive land cover, and beekeeper accessibility). Relying on suitability alone would ignore seasonal flowering peaks and keep colonies static even during nectar dearth.
- Combining both via a convex combination $(\alpha + \beta = 1)$ creates an interpretable, normalized score where stakeholders can adjust the priority between seasonal bloom chasing ($\alpha$) and baseline site quality ($\beta$).

### 3.2 Transition Cost Function $C(i, j)$

$$C(i, j) = \lambda_{\text{distance}} \cdot \tilde{d}(i, j) + \lambda_{\text{migration}} \cdot \mathbb{I}(i \neq j)$$

where:
- $\tilde{d}(i, j) \in [0, 1]$ is the **normalized travel distance** between location $i$ and location $j$:
  $$\tilde{d}(i, j) = \begin{cases} \dfrac{d(i, j)}{D_{\max}} & \text{if } D_{\max} > 0 \\ 0 & \text{if } D_{\max} = 0 \end{cases}, \qquad D_{\max} = \max_{u, v \in \mathcal{L}} d(u, v)$$
- $\mathbb{I}(i \neq j)$ is the **migration indicator**:
  $$\mathbb{I}(i \neq j) = \begin{cases} 0 & \text{if } i = j \text{ (colony stays)} \\ 1 & \text{if } i \neq j \text{ (colony moves)} \end{cases}$$
- $\lambda_{\text{distance}} \ge 0$ scales the penalty for distance traveled.
- $\lambda_{\text{migration}} \ge 0$ adds a fixed penalty whenever a relocation occurs, regardless of distance.

Note that when staying at the same location ($i = j$), since $d(i, i) = 0$ and $\mathbb{I}(i \neq i) = 0$, we always have $C(i, i) = 0$.

### 3.3 Why Normalization Is Necessary

Monthly rewards $R(m, l)$ lie strictly in $[0, 1]$. Raw distances $d(i, j)$ in `travel_matrix.csv` are measured in kilometres (for example, `72 km` to `215 km` in the sample dataset).

If raw kilometres were subtracted directly from $R(m, l)$:
1. **Scale Dominance:** Subtracting `100` (km) from a reward of `0.85` yields `-99.15`. The travel term would be over 100× larger than the maximum possible monthly reward, forcing the optimizer to almost never move even when moving is strongly beneficial.
2. **Unit Sensitivity:** Changing distance units (e.g., kilometres to miles or metres) would drastically alter the optimal schedule unless $\lambda_{\text{distance}}$ were manually rescaled every time.
3. **Uninterpretable Weights:** With $\tilde{d}(i, j) \in [0, 1]$, both reward and transition components sit on the same unitless $[0, 1]$ scale. A setting like $\lambda_{\text{distance}} = 0.20$ has a clear meaning: *the longest possible single-month trip costs the equivalent of 0.20 reward points*.

Similarly, separating $\lambda_{\text{migration}} \cdot \mathbb{I}(i \neq j)$ from $\lambda_{\text{distance}} \cdot \tilde{d}(i, j)$ models two distinct real-world costs:
- **Variable travel cost** ($\lambda_{\text{distance}}$): fuel, transit time, and transit stress proportional to distance.
- **Fixed relocation cost** ($\lambda_{\text{migration}}$): hive loading/unloading labor, colony reorientation stress, and setup effort incurred on *any* move, even a short one.

---

## 4. Dynamic Programming State

Define the 2D Dynamic Programming table $DP[m][l]$ for $m \in \{1, \dots, M\}$ and $l \in \mathcal{L}$:

> **$DP[m][l]$** = the maximum achievable cumulative objective score from Month $1$ through Month $m$, given that the colony is placed at location $l$ during Month $m$.

Alongside $DP[m][l]$, we maintain a predecessor (backpointer) table $\text{prev}[m][l]$ of the same dimensions:

> **$\text{prev}[m][l]$** = the optimal location $i \in \mathcal{L}$ in Month $m - 1$ that transitions into location $l$ in Month $m$ to achieve $DP[m][l]$ (with $\text{prev}[1][l] = \text{None}$, or $l_0$ if an initial location is supplied).

---

## 5. Base Case (Month $m = 1$)

### Case A — Default (No Initial Location Supplied)

At the start of the planning horizon, the colony may begin at any candidate location $l \in \mathcal{L}$ with no prior transition cost:

$$DP[1][l] = R(1, l), \qquad \text{prev}[1][l] = \text{None} \qquad \forall l \in \mathcal{L}$$

### Case B — Optional Initial Location $l_0 \in \mathcal{L}$ Supplied

If the colony starts at a known location $l_0$ before Month 1, reaching location $l$ for Month 1 incurs the transition cost $C(l_0, l)$ (which is $0$ if $l = l_0$):

$$DP[1][l] = R(1, l) - C(l_0, l), \qquad \text{prev}[1][l] = l_0 \qquad \forall l \in \mathcal{L}$$

---

## 6. Recurrence Relation

For every subsequent month $m = 2, 3, \dots, M$ and every candidate location $l \in \mathcal{L}$:

$$DP[m][l] = R(m, l) + \max_{i \in \mathcal{L}} \Big( DP[m - 1][i] - C(i, l) \Big)$$

The best previous location is recorded as:

$$\text{prev}[m][l] = \arg\max_{i \in \mathcal{L}} \Big( DP[m - 1][i] - C(i, l) \Big)$$

### Step-by-Step Beginner Explanation

1. Suppose we want to end up at location $l$ in Month $m$.
2. Regardless of where we came from, being at location $l$ in Month $m$ earns us the monthly reward $R(m, l)$.
3. In Month $m - 1$, we could have been at **any** of the $L$ locations $i \in \mathcal{L}$ — including $i = l$ (meaning we simply stayed put and paid $C(l, l) = 0$).
4. For each candidate previous location $i$, we already know the best possible cumulative score up to Month $m - 1$ ending at $i$: that is $DP[m - 1][i]$.
5. Moving from $i$ to $l$ deducts the transition cost $C(i, l)$, giving a pre-reward score of $DP[m - 1][i] - C(i, l)$.
6. We pick the previous location $i$ that maximizes $DP[m - 1][i] - C(i, l)$, add $R(m, l)$, store the result in $DP[m][l]$, and remember that winning $i$ in $\text{prev}[m][l]$.

### Deterministic Tie-Breaking Policy

If two previous locations $i_1$ and $i_2$ yield the exact same score (within floating-point tolerance, e.g., $10^{-12}$):
1. Prefer **staying** ($i = l$) if tied, to avoid pointless migration.
2. Otherwise, prefer the location with the **smaller `location_id`** (lexicographic order) so outputs are 100% reproducible.

---

## 7. Final Selection and Backtracking

### 7.1 Selecting the Final Location

Once all $M$ rows of $DP$ are filled, the global optimal objective value is the maximum entry in the last month's row:

$$J^* = \max_{l \in \mathcal{L}} DP[M][l], \qquad l^*_M = \arg\max_{l \in \mathcal{L}} DP[M][l]$$

(If multiple locations tie in Month $M$, pick the lexicographically smallest `location_id` for determinism.)

### 7.2 Reconstructing the Migration Sequence

We trace backwards from Month $M$ to Month $1$ using the $\text{prev}$ table:

1. Set $l^*_M = \arg\max_{l \in \mathcal{L}} DP[M][l]$.
2. For $m = M, M - 1, \dots, 2$:
   $$l^*_{m-1} = \text{prev}[m][l^*_m]$$
3. Reverse the collected list to obtain the chronological optimal schedule:
   $$\pi^* = (l^*_1, l^*_2, \dots, l^*_M)$$

From $\pi^*$, we directly read off each month's forage score, suitability score, reward, previous location, travel distance $d(l^*_{m-1}, l^*_m)$, transition cost $C(l^*_{m-1}, l^*_m)$, and cumulative score $DP[m][l^*_m]$.

---

## 8. Optimizer Input / Output Interface Specification

> **Note:** This section defines the planned API contract for `optimizer.py`. The implementation itself will be written in Stage 3.

### 8.1 Proposed Function Signature

```python
def optimize_apiary_schedule(
    suitability_df: pd.DataFrame,
    flowering_df: pd.DataFrame,
    travel_matrix_df: pd.DataFrame,
    alpha: float = 0.6,
    beta: float = 0.4,
    lambda_distance: float = 0.2,
    lambda_migration: float = 0.1,
    initial_location: str | None = None,
) -> tuple[pd.DataFrame, dict]:
    """
    Find the optimal seasonal apiary schedule using Dynamic Programming.
    Returns (schedule_df, summary_dict).
    """
```

### 8.2 Expected Inputs

| Parameter | Type | Expected Format / Constraints |
|---|---|---|
| `suitability_df` | `pd.DataFrame` | Columns: `location_id`, `suitability_score` (values in $[0, 1]$). No duplicate `location_id`s. |
| `flowering_df` | `pd.DataFrame` | Columns: `location_id`, `month`, `forage_score` (values in $[0, 1]$). Complete coverage for all locations and months $1 \dots M$. |
| `travel_matrix_df` | `pd.DataFrame` | Square matrix with `location_id` as both row index and column names; non-negative distances in km; `0` on diagonal. |
| `alpha`, `beta` | `float` | Reward weights with $\alpha \ge 0$, $\beta \ge 0$, and $\alpha + \beta = 1.0$. |
| `lambda_distance` | `float` | Non-negative penalty weight for normalized travel distance. |
| `lambda_migration` | `float` | Non-negative fixed penalty weight per migration event. |
| `initial_location` | `str \| None` | Optional starting `location_id` prior to Month 1. If provided, must exist in `suitability_df["location_id"]`. |

### 8.3 Expected Outputs

1. **`schedule_df` (`pd.DataFrame`)** — one row per month ($m = 1 \dots M$), eventually saved to `results/optimized_schedule.csv`:

| Column Name | Description |
|---|---|
| `month` | Month number ($1 \dots M$) |
| `location_id` | Selected optimal location ID $l^*_m$ |
| `forage_score` | Monthly forage score $F(m, l^*_m)$ |
| `suitability_score` | Site suitability score $S(l^*_m)$ |
| `monthly_reward` | Computed reward $R(m, l^*_m)$ |
| `previous_location` | Location in Month $m - 1$ (`None` / empty for Month 1 unless `initial_location` is supplied) |
| `travel_distance` | Distance in kilometres $d(\text{prev}, l^*_m)$ (`0.0` for Month 1 without `initial_location`, or when staying) |
| `transition_cost` | Computed transition penalty $C(\text{prev}, l^*_m)$ |
| `cumulative_score` | Running cumulative objective score $DP[m][l^*_m]$ |

2. **`summary_dict` (`dict`)** — high-level metrics for logging and evaluation:
   - `total_objective_score` ($J^*$)
   - `total_reward` ($\sum R$)
   - `total_transition_cost` ($\sum C$)
   - `total_travel_distance` (total km)
   - `num_migrations` (count of months where location changed)

---

## 9. Constraints and Assumptions

### 9.1 Prototype Assumptions

1. **Single Location per Month:** Exactly one candidate location is selected for each month $m \in \{1, \dots, M\}$.
2. **Staying Allowed:** A colony may remain at the same location across consecutive months ($l_m = l_{m-1}$) at zero transition cost ($C(l, l) = 0$).
3. **Relocation Allowed:** A colony may move between any two candidate locations between consecutive months.
4. **Non-Negative Distances:** All entries in the travel matrix satisfy $d(i, j) \ge 0$ with $d(i, i) = 0$.
5. **No Implicit Starting Site:** For Month 1, no initial location is assumed unless `initial_location` is explicitly supplied by the caller.
6. **Bounded Scores:** Every forage score $F(m, l)$ and suitability score $S(l)$ must lie in $[0, 1]$.
7. **Valid Location Metadata:** All locations must have unique, non-empty `location_id` values and valid geographical coordinates (`latitude` in $[-90, 90]$, `longitude` in $[-180, 180]$).
8. **Complete Monthly Coverage:** Every candidate location must have a valid `forage_score` for every month $1 \dots M$ with no missing (`NaN`) entries.
9. **No Unconfigured Hard Limits:** Maximum travel distance per move and minimum stay duration are **not** enforced in the base prototype unless explicitly configured.

### 9.2 How Future Optional Constraints Would Affect the DP

If we extend the model later, each constraint modifies the DP in a well-defined way:

| Future Constraint | Effect on DP State | Effect on Transitions | New Time Complexity |
|---|---|---|---|
| **Max single-move distance** ($d(i, l) \le D_{\text{limit}}$) | **None** — state stays $DP[m][l]$ | Disallow transitions where $d(i, l) > D_{\text{limit}}$ (treat $C(i, l) = +\infty$) | $O(M \cdot L^2)$ (unchanged) |
| **Minimum stay duration** ($K_{\min}$ consecutive months before moving) | **Augmented** to $DP[m][l][s]$, where $s \in \{1, \dots, K_{\min}\}$ counts consecutive months spent at $l$ (capped at $K_{\min}$) | Staying increments $s \to \min(s + 1, K_{\min})$; moving to $j \neq l$ is permitted only from $s = K_{\min}$ and resets $s' = 1$ | $O(M \cdot L \cdot (L + K_{\min}))$ |
| **Maximum total migrations** (at most $K_{\text{moves}}$ moves in the year) | **Augmented** to $DP[m][l][k]$, where $k \in \{0, \dots, K_{\text{moves}}\}$ is moves used so far | Staying keeps $k$ unchanged; moving transitions from $k - 1$ to $k$ (for $k \ge 1$) | $O(M \cdot L^2 \cdot K_{\text{moves}})$ |

---

## 10. Hand-Verifiable Example (3 Locations $\times$ 3 Months)

> **Disclaimer:** The numbers below are **small synthetic illustrative values** chosen strictly for manual verification of the algorithm.

### 10.1 Setup & Parameters

- **Locations:** $\mathcal{L} = \{A, B, C\}$ ($L = 3$)
- **Months:** $\mathcal{M} = \{1, 2, 3\}$ ($M = 3$)
- **Weights:** $\alpha = 0.6$, $\beta = 0.4$, $\lambda_{\text{distance}} = 0.20$, $\lambda_{\text{migration}} = 0.10$
- **Initial location:** None (free choice in Month 1)

**Provisional Suitability Scores $S(l)$:**

| Location $l$ | $S(l)$ |
|---|---|
| `A` | `0.80` |
| `B` | `0.70` |
| `C` | `0.60` |

**Monthly Forage Scores $F(m, l)$:**

| Month $m$ | `A` | `B` | `C` |
|---|---|---|---|
| Month 1 | `0.90` | `0.50` | `0.40` |
| Month 2 | `0.40` | `0.90` | `0.50` |
| Month 3 | `0.30` | `0.80` | `0.90` |

**Travel Distance Matrix $d(i, j)$ (km) and Normalized Distance $\tilde{d}(i, j) = d(i, j) / 200$:**

Here $D_{\max} = 200\text{ km}$.

| From \ To | `A` | `B` | `C` |
|---|---|---|---|
| `A` | `0 km` (`0.0`) | `100 km` (`0.5`) | `200 km` (`1.0`) |
| `B` | `100 km` (`0.5`) | `0 km` (`0.0`) | `100 km` (`0.5`) |
| `C` | `200 km` (`1.0`) | `100 km` (`0.5`) | `0 km` (`0.0`) |

### 10.2 Step 1 — Compute Monthly Rewards $R(m, l)$

Using $R(m, l) = 0.6 \cdot F(m, l) + 0.4 \cdot S(l)$:

- **Month 1:**
  - $R(1, A) = 0.6(0.90) + 0.4(0.80) = 0.54 + 0.32 = \mathbf{0.86}$
  - $R(1, B) = 0.6(0.50) + 0.4(0.70) = 0.30 + 0.28 = \mathbf{0.58}$
  - $R(1, C) = 0.6(0.40) + 0.4(0.60) = 0.24 + 0.24 = \mathbf{0.48}$
- **Month 2:**
  - $R(2, A) = 0.6(0.40) + 0.4(0.80) = 0.24 + 0.32 = \mathbf{0.56}$
  - $R(2, B) = 0.6(0.90) + 0.4(0.70) = 0.54 + 0.28 = \mathbf{0.82}$
  - $R(2, C) = 0.6(0.50) + 0.4(0.60) = 0.30 + 0.24 = \mathbf{0.54}$
- **Month 3:**
  - $R(3, A) = 0.6(0.30) + 0.4(0.80) = 0.18 + 0.32 = \mathbf{0.50}$
  - $R(3, B) = 0.6(0.80) + 0.4(0.70) = 0.48 + 0.28 = \mathbf{0.76}$
  - $R(3, C) = 0.6(0.90) + 0.4(0.60) = 0.54 + 0.24 = \mathbf{0.78}$

### 10.3 Step 2 — Compute Transition Costs $C(i, j)$

Using $C(i, j) = 0.20 \cdot \tilde{d}(i, j) + 0.10 \cdot \mathbb{I}(i \neq j)$:

- Staying ($i = j$): $0.20(0) + 0.10(0) = \mathbf{0.00}$
- $A \leftrightarrow B$ or $B \leftrightarrow C$: $0.20(0.5) + 0.10(1) = 0.10 + 0.10 = \mathbf{0.20}$
- $A \leftrightarrow C$: $0.20(1.0) + 0.10(1) = 0.20 + 0.10 = \mathbf{0.30}$

| From \ To | `A` | `B` | `C` |
|---|---|---|---|
| `A` | `0.00` | `0.20` | `0.30` |
| `B` | `0.20` | `0.00` | `0.20` |
| `C` | `0.30` | `0.20` | `0.00` |

### 10.4 Step 3 — Fill the DP Table

#### Month 1 (Base Case)
- $DP[1][A] = 0.86$, $\text{prev}[1][A] = \text{None}$
- $DP[1][B] = 0.58$, $\text{prev}[1][B] = \text{None}$
- $DP[1][C] = 0.48$, $\text{prev}[1][C] = \text{None}$

#### Month 2
- **Ending at `A`** ($R(2, A) = 0.56$):
  - From `A`: $0.86 - 0.00 = \mathbf{0.86}$ *(best)*
  - From `B`: $0.58 - 0.20 = 0.38$
  - From `C`: $0.48 - 0.30 = 0.18$
  - $\implies DP[2][A] = 0.56 + 0.86 = \mathbf{1.42}$, $\text{prev}[2][A] = A$
- **Ending at `B`** ($R(2, B) = 0.82$):
  - From `A`: $0.86 - 0.20 = \mathbf{0.66}$ *(best)*
  - From `B`: $0.58 - 0.00 = 0.58$
  - From `C`: $0.48 - 0.20 = 0.28$
  - $\implies DP[2][B] = 0.82 + 0.66 = \mathbf{1.48}$, $\text{prev}[2][B] = A$
- **Ending at `C`** ($R(2, C) = 0.54$):
  - From `A`: $0.86 - 0.30 = \mathbf{0.56}$ *(best)*
  - From `B`: $0.58 - 0.20 = 0.38$
  - From `C`: $0.48 - 0.00 = 0.48$
  - $\implies DP[2][C] = 0.54 + 0.56 = \mathbf{1.10}$, $\text{prev}[2][C] = A$

#### Month 3
- **Ending at `A`** ($R(3, A) = 0.50$):
  - From `A`: $1.42 - 0.00 = \mathbf{1.42}$ *(best)*
  - From `B`: $1.48 - 0.20 = 1.28$
  - From `C`: $1.10 - 0.30 = 0.80$
  - $\implies DP[3][A] = 0.50 + 1.42 = \mathbf{1.92}$, $\text{prev}[3][A] = A$
- **Ending at `B`** ($R(3, B) = 0.76$):
  - From `A`: $1.42 - 0.20 = 1.22$
  - From `B`: $1.48 - 0.00 = \mathbf{1.48}$ *(best)*
  - From `C`: $1.10 - 0.20 = 0.90$
  - $\implies DP[3][B] = 0.76 + 1.48 = \mathbf{2.24}$, $\text{prev}[3][B] = B$
- **Ending at `C`** ($R(3, C) = 0.78$):
  - From `A`: $1.42 - 0.30 = 1.12$
  - From `B`: $1.48 - 0.20 = \mathbf{1.28}$ *(best)*
  - From `C`: $1.10 - 0.00 = 1.10$
  - $\implies DP[3][C] = 0.78 + 1.28 = \mathbf{2.06}$, $\text{prev}[3][C] = B$

#### Complete DP & Backpointer Table

| Month $m$ | `A` ($DP$ / $\text{prev}$) | `B` ($DP$ / $\text{prev}$) | `C` ($DP$ / $\text{prev}$) |
|---|---|---|---|
| Month 1 | `0.86` / `None` | `0.58` / `None` | `0.48` / `None` |
| Month 2 | `1.42` / `A` | `1.48` / `A` | `1.10` / `A` |
| Month 3 | `1.92` / `A` | **`2.24` / `B`** | `2.06` / `B` |

### 10.5 Step 4 — Backtracking & Verification

1. **Best final state:** $\max(1.92, 2.24, 2.06) = \mathbf{2.24}$ at $l^*_3 = B$.
2. **Trace back:**
   - Month 3: `B` $\leftarrow \text{prev}[3][B] =$ `B`
   - Month 2: `B` $\leftarrow \text{prev}[2][B] =$ `A`
   - Month 1: `A` $\leftarrow \text{prev}[1][A] =$ `None`
3. **Optimal schedule:** **`A` $\to$ `B` $\to$ `B`**

| Month | Location | Forage | Suitability | Reward | Prev Location | Distance (km) | Transition Cost | Cumulative Score |
|---|---|---|---|---|---|---|---|---|
| 1 | `A` | `0.90` | `0.80` | `0.86` | `None` | `0` | `0.00` | `0.86` |
| 2 | `B` | `0.90` | `0.70` | `0.82` | `A` | `100` | `0.20` | `1.48` |
| 3 | `B` | `0.80` | `0.70` | `0.76` | `B` | `0` | `0.00` | **`2.24`** |

**Manual Verification:**
- Total reward $= 0.86 + 0.82 + 0.76 = 2.44$
- Total transition cost $= 0.20 + 0.00 = 0.20$
- Final objective score $= 2.44 - 0.20 = \mathbf{2.24}$

**Key Insight:** In Month 2, moving `A` $\to$ `B` is worthwhile because the reward jump ($+0.26$) exceeds the transition cost ($-0.20$). In Month 3, even though `C` has the highest forage (`0.90`) and slightly higher reward (`0.78` vs `0.76`), moving `B` $\to$ `C` would lose $0.20$ to gain only $0.02$ (net score `2.06` vs `2.24`). The DP correctly chooses to stay at `B`.

---

## 11. Edge Cases & Validation Rules

| Edge Case | Expected Behavior |
|---|---|
| **Only one candidate location ($L = 1$)** | $D_{\max} = 0$, so normalized distance defaults to `0.0` (avoiding division by zero). The colony stays at that single location for all $M$ months with `0` migrations and `0.0` transition cost. |
| **All locations have equal forage scores** | Forage no longer differentiates sites. The optimizer selects the location with the highest suitability $S(l)$ and stays there all year (since moving incurs non-negative cost for no gain). |
| **All locations have equal suitability** | Suitability becomes a constant offset $\beta \cdot S$. Decisions are driven purely by seasonal forage variations $F(m, l)$ vs. transition costs $C(i, j)$. |
| **Staying at the same location is always possible** | Self-transitions $(l \to l)$ are always included in the $\max_{i \in \mathcal{L}}$ search with $d(l, l) = 0$ and $C(l, l) = 0$. |
| **Zero travel distance between two distinct locations ($d(i, j) = 0, i \neq j$)** | Distance penalty is $0$, **but** the migration indicator $\mathbb{I}(i \neq j) = 1$ still applies, so $C(i, j) = \lambda_{\text{migration}}$. Moving is still recognized as a distinct site change. |
| **Missing monthly forage values** | Validation fails fast with a descriptive `ValueError` listing the missing `(location_id, month)` pairs rather than silently filling zeros. |
| **Invalid scores outside $[0, 1]$** | Validation checks $0 \le F(m, l) \le 1$, $0 \le S(l) \le 1$, and non-negative distances $d(i, j) \ge 0$, raising a `ValueError` if violated. |
| **Invalid or mismatched location IDs** | Validation verifies that the set of `location_id`s in `suitability_df`, `flowering_df`, and both axes of `travel_matrix_df` match identically (and that `initial_location`, if given, belongs to that set). Any mismatch raises a `ValueError`. |

---

## 12. Complexity Analysis

Let $L = |\mathcal{L}|$ be the number of candidate locations and $M$ be the number of months.

### 12.1 Time Complexity

1. **Input validation & distance normalization:** $O(L^2 + M \cdot L)$
2. **Base case (Month 1):** Evaluating $DP[1][l]$ for each of $L$ locations takes $O(L)$.
3. **DP table fill (Months $2 \dots M$):**
   - Outer loop over $M - 1$ months.
   - Middle loop over $L$ current locations $l$.
   - Inner loop over $L$ previous locations $i$ to compute $\max_i (DP[m-1][i] - C(i, l))$, taking $O(1)$ per pair $(i, l)$.
   - Total transition evaluations: $(M - 1) \cdot L^2 = O(M \cdot L^2)$.
4. **Final maximum & backtracking:** $O(L) + O(M)$.

$$\text{Total Time Complexity} = \mathbf{O(M \cdot L^2)}$$

**Comparison with Brute Force:**
Exhaustively enumerating every possible $M$-month sequence checks $L^M$ schedules, taking $O(M \cdot L^M)$ time.
- Even for our small 4-location, 12-month sample dataset ($L = 4, M = 12$):
  - **Brute force:** $4^{12} = 16{,}777{,}216$ schedules.
  - **Dynamic Programming:** $11 \times 4^2 = 176$ transition checks.
- For $L = 20, M = 12$:
  - **Brute force:** $20^{12} \approx 4.1 \times 10^{15}$ schedules (infeasible).
  - **Dynamic Programming:** $11 \times 20^2 = 4{,}400$ transition checks (instantaneous).

### 12.2 Space Complexity

- `DP` table: $M \times L$ floats $\implies O(M \cdot L)$
- `prev` (backpointer) table: $M \times L$ entries $\implies O(M \cdot L)$
- Travel distance matrix: $L \times L$ floats $\implies O(L^2)$

$$\text{DP Table Space Complexity} = \mathbf{O(M \cdot L)}, \qquad \text{Total Auxiliary Space} = \mathbf{O(M \cdot L + L^2)}$$

*(Note: Although $DP$ values alone could be computed with two rolling rows of size $O(L)$, full schedule reconstruction requires storing the $M \times L$ `prev` table, so total DP space remains $O(M \cdot L)$.)*

---

## 13. Why Dynamic Programming Is Appropriate

Dynamic Programming is the ideal algorithmic paradigm for the Seasonal Apiary Planner for four concrete reasons:

1. **Optimal Substructure:** If $(l^*_1, \dots, l^*_{m-1}, l^*_m)$ is an optimal schedule through Month $m$ ending at $l^*_m$, then its prefix $(l^*_1, \dots, l^*_{m-1})$ must be an optimal schedule through Month $m - 1$ ending at $l^*_{m-1}$. Otherwise, replacing the prefix with a better one would strictly improve the Month $m$ total without changing $R(m, l^*_m)$ or $C(l^*_{m-1}, l^*_m)$.
2. **Overlapping Subproblems:** When evaluating all $L$ candidate locations in Month $m$, every target location $l$ reuses the exact same optimal prefix scores $DP[m - 1][i]$ for $i \in \mathcal{L}$. Computing and memoizing each subproblem once avoids exponential recomputation.
3. **Markov Transition Property:** The transition cost $C(l_{m-1}, l_m)$ depends only on the immediately preceding location and the current location, keeping the state compact ($DP[m][l]$).
4. **Global Optimality vs. Myopic Heuristics:** Unlike a Greedy algorithm — which picks the locally best site each month and can get trapped in unnecessary back-and-forth moves or miss a better multi-month trajectory — Dynamic Programming evaluates the entire 12-month horizon jointly and **guarantees the globally optimal schedule** in polynomial time $O(M \cdot L^2)$ while remaining transparent and easy to audit.

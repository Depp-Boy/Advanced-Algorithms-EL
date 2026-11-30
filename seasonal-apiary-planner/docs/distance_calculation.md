# Distance Matrix Generation & Road-Network Integration

> **Important Distinction:** Straight-line Haversine values are geometric approximations, and OSRM outputs are **road-network estimates** derived from OpenStreetMap data — **neither** should be presented as field-verified real-world travel distances. Furthermore, the coordinates currently in `data/locations.csv` are **simulated sample coordinates** for development and testing, **not** verified apiary locations.

---

## 1. Why the Project Requires a Distance Matrix

In migratory beekeeping, moving honeybee colonies between candidate sites is not free: longer trips consume more fuel, take more time, increase transport stress on bees, and create logistical risk.

The Dynamic Programming (DP) optimizer in `optimizer.py` evaluates every possible move from a previous month's site $i$ to the next month's site $j$. To do this quickly and accurately, it needs a precomputed square **travel distance matrix** $d(i, j)$ (in kilometres) storing the distance from every candidate location $i$ to every candidate location $j$, indexed by `location_id`.

---

## 2. How the Haversine Formula Works Conceptually

The Earth is roughly spherical rather than flat. Measuring distance on a sphere means finding the shortest path along the Earth's curved surface — called the **great-circle distance** ("as the crow flies").

Given two points $(\phi_1, \lambda_1)$ and $(\phi_2, \lambda_2)$ in radians (converted from latitude and longitude in degrees):

$$a = \sin^2\!\left(\frac{\phi_2 - \phi_1}{2}\right) + \cos(\phi_1)\cos(\phi_2)\sin^2\!\left(\frac{\lambda_2 - \lambda_1}{2}\right)$$

$$c = 2 \cdot \operatorname{atan2}\!\big(\sqrt{a},\; \sqrt{1 - a}\big)$$

$$d = R \cdot c$$

where $R = 6371.0\text{ km}$ is Earth's mean radius (`EARTH_RADIUS_KM` in `distance_matrix.py`).

**Intuition:**
- $a$ captures the squared half-chord length between the two points on a unit sphere.
- $c$ converts that chord into the central angle (in radians) between the two points as seen from the center of the Earth.
- Multiplying the central angle $c$ by Earth's radius $R$ gives the arc length in kilometres.
- Identical coordinates yield $\Delta \phi = 0, \Delta \lambda = 0 \implies d = 0\text{ km}$.

Haversine requires **no internet connection**, executes instantaneously, and is always symmetric ($d(i, j) = d(j, i)$), making it ideal for offline development and unit testing.

---

## 3. Why Haversine Distance Differs from Road Distance

A honeybee transport vehicle cannot fly in a straight line over hills, rivers, reservoirs, or forest reserves. Real roads wind around terrain — especially in hilly regions like Karnataka's Western Ghats (Kodagu, Chikkamagaluru, Shivamogga).

Because of curves, elevation detours, river crossings, and highway networks, **road driving distance is almost always longer than Haversine distance** (commonly 20% to 60%+ longer in mountainous areas). Using straight-line distance alone can make two sites across a mountain ridge look artificially close when the actual driving route requires a major detour.

---

## 4. What OpenStreetMap and OSRM Do

- **OpenStreetMap (OSM)** is a free, open, community-maintained map database of the world's roads, highways, one-way restrictions, junctions, and geographic features.
- **OSRM (Open Source Routing Machine)** is a high-speed open-source routing engine that builds a routable road graph from OpenStreetMap data and computes shortest/fastest driving paths over real road segments.

Together, OSM provides the underlying road map and OSRM computes the road-network distance estimates used in our `road` mode.

---

## 5. How the OSRM Table API Generates Distances Between Multiple Locations

Instead of making $L \times (L - 1)$ separate point-to-point route requests, `distance_matrix.py` uses the **OSRM Table API**, which computes an entire $L \times L$ matrix in a **single HTTP request**:

```text
GET {base_url}/table/v1/{profile}/{lon1},{lat1};{lon2},{lat2};...;{lonL},{latL}?annotations=distance
```

Key details handled by `calculate_road_matrix()`:
1. **Coordinate order:** OSRM strictly expects `longitude,latitude` (the reverse of the usual `latitude,longitude` order).
2. **Distance annotation:** Passing `?annotations=distance` asks OSRM to return road distances (in **metres**) rather than only travel durations.
3. **Unit conversion:** Every returned distance in metres is divided by `1000.0` to produce kilometres.
4. **Strict validation (no silent fallback):** The function verifies HTTP status, checks `code == "Ok"`, verifies the returned matrix is $L \times L$, and raises a clear error if any pair has a `null` (unroutable) distance or if the server times out. It **never** silently replaces failed road distances with zeros or Haversine values.

---

## 6. Why OSRM Road Distances May Be Asymmetric

Unlike straight-line Haversine distance, road-network travel is **directional**, so $d(A, B)$ does not always equal $d(B, A)$:

- **One-way streets and divided highways** can require a detour loop in one direction.
- **Highway interchange ramps and turn restrictions** may force a longer exit/re-entry path on the return trip.
- **Snap points on dual carriageways** can place the start/end of a route on opposite lanes of a divided road.

For this reason, `distance_matrix.py` preserves directional OSRM distances as returned, and `optimizer.py` accepts asymmetric travel matrices without forcing symmetry.

---

## 7. How the Distance Matrix Is Consumed by the DP Optimizer

Inside `optimizer.py`, the travel matrix enters the Dynamic Programming transition cost:

$$C(i, j) = \lambda_{\text{distance}} \cdot \frac{d(i, j)}{D_{\max}} + \lambda_{\text{migration}} \cdot \mathbb{I}(i \neq j)$$

where:
- $D_{\max} = \max_{u, v} d(u, v)$ is the largest distance in the matrix (normalizing all distances to $[0, 1]$).
- When evaluating a move from previous-month location $i$ to current-month location $j$, the DP recurrence explicitly reads the **directed** entry `d(i, j)` (row `i`, column `j`):
  $$DP[m][j] = R(m, j) + \max_{i \in \mathcal{L}} \big(DP[m - 1][i] - C(i, j)\big)$$
- Because the recurrence already distinguishes source `i` from destination `j`, asymmetric road distances work naturally without changing the DP recurrence, objective function, backtracking, or tie-breaking.

---

## 8. How Changing a Distance Can Change the Optimal Migration Schedule

Moving from site $i$ to site $j$ is only chosen if the reward gained over subsequent months outweighs the transition cost $C(i, j)$.

- **Shorter distance (e.g., Haversine):** If site `B` looks only 80 km away straight-line, moving `A -> B` may have a small transition penalty and appear worthwhile for a modest bloom peak.
- **Longer road distance (e.g., OSRM):** If the actual winding road around a ghat section is 145 km, the normalized distance penalty increases. The DP optimizer may decide that paying the higher road transition cost is no longer worth a brief forage gain — and instead choose to stay at `A` or route to a better-connected site `C`.
- **Asymmetric distances:** If `A -> B` is short (e.g., 20 km) while returning `B -> A` is much longer (e.g., 200 km), the optimizer may move `A -> B` when `B` blooms, but avoid moving back `B -> A` later.

---

## 9. How to Run Both Distance Modes

From inside `Advanced-Algorithms-EL\seasonal-apiary-planner` with your virtual environment activated:

### Haversine Mode (Offline, Default)
```powershell
python distance_matrix.py --mode haversine
```
Saves to `data/travel_matrix_haversine.csv`.

### Road Mode (OSRM Table API)
```powershell
python distance_matrix.py --mode road
```
Saves to `data/travel_matrix_road.csv`. The OSRM API request is only made when `--mode road` is explicitly selected.

### Custom Paths or OSRM Options
```powershell
python distance_matrix.py --mode haversine --locations data/locations.csv --output data/custom_haversine.csv
python distance_matrix.py --mode road --timeout 45 --profile driving
```

Neither command overwrites the original `data/travel_matrix.csv` automatically.

---

## 10. Limitations & Disclaimers

1. **OpenStreetMap Road Coverage & Completeness:** Rural, forest, and agricultural access tracks near remote apiary sites may be missing, outdated, or misclassified in OpenStreetMap.
2. **OSRM Routing Profile:** The default `driving` profile models standard passenger-car routing, not specialized trucks carrying heavy beehive loads (which may face weight, width, or steep-gradient limits).
3. **No Guarantee of Current Road Conditions or Accessibility:** OSRM estimates do not reflect live traffic, monsoon landslides, road closures, seasonal mud tracks, or private-property gates.
4. **Public Demo Server Availability & Rate Limits:** The default public endpoint (`https://router.project-osrm.org`) is a community demo server with no uptime SLA and strict usage/rate limits. For heavy or production workloads, a self-hosted OSRM instance should be used.
5. **Simulated Coordinates:** The locations currently in `data/locations.csv` are **illustrative sample coordinates** for algorithm testing and must **not** be treated as verified apiary sites or real-world travel recommendations.

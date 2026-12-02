# RaftarExpress — Mathematical VRP Formulation & Complexity Analysis

## 1. Problem Statement
RaftarExpress dispatches a fleet of $K$ riders ($k \in \{1, \dots, K\}$, up to 800 riders citywide) from fulfillment hubs $H$ across Lahore to serve $N$ customer stops ($i \in \{1, \dots, N\}$). Each motorcycle rider has a maximum payload capacity $Q = 25\text{ kg}$, a shift window $[E_k, L_k]$, and optional prayer/meal break intervals, while customers have time windows $[a_i, b_i]$ (e.g., express orders before 1:00 PM) and parcel weights $q_i$.

---

## 2. Mixed-Integer Linear Programming (MILP) Formulation (VRPTW + Capacity + PDP)

### Sets & Parameters
- $V = \{0\} \cup C$: Set of nodes, where $0$ is the hub depot and $C = \{1, \dots, N\}$ are customer/pickup/delivery stops.
- $K$: Set of available riders (vehicles).
- $c_{ij}$: Road network distance (km) from node $i$ to node $j$ (from OSRM / Lahore OSM network).
- $\tau_{ij}$: Road travel time (min) from node $i$ to node $j$, plus service time $s_i$ at node $i$.
- $q_i$: Parcel demand/weight (kg) at node $i$ ($q_i > 0$ for pickup, $q_i < 0$ or cumulative delivery load for dropoff); bike limit $Q = 25\text{ kg}$.
- $[a_i, b_i]$: Allowed service time window at node $i$.
- $[E_k, L_k]$: Shift start and end time for rider $k$.
- $P \subseteq C \times C$: Set of Pickup-and-Delivery pairs $(p, d)$.

### Decision Variables
- $x_{ijk} \in \{0, 1\}$: $1$ if rider $k$ travels directly from node $i$ to node $j$, $0$ otherwise.
- $t_{ik} \ge 0$: Arrival/service start time of rider $k$ at node $i$.
- $u_{ik} \ge 0$: Cumulative load carried by rider $k$ upon departing node $i$.
- $w_i \ge 0$: Time-window lateness slack (for soft-SLA / trade-off experiments).

### Objective Function
Minimize total road distance, lateness penalties, and workload imbalance across riders:
$$\min \sum_{k \in K} \sum_{i \in V} \sum_{j \in V} c_{ij} x_{ijk} + \lambda_{\text{TW}} \sum_{i \in C} w_i + \lambda_{\text{fair}} \left( \max_{k \in K} D_k - \min_{k \in K} D_k \right)$$
where $D_k = \sum_{i,j \in V} c_{ij} x_{ijk}$ is the total distance assigned to rider $k$.

### Constraints
1. **Every customer visited exactly once**:
   $$\sum_{k \in K} \sum_{j \in V, j \neq i} x_{ijk} = 1 \quad \forall i \in C$$
2. **Flow conservation (route continuity)**:
   $$\sum_{i \in V, i \neq h} x_{ihk} - \sum_{j \in V, j \neq h} x_{hjk} = 0 \quad \forall h \in C, \forall k \in K$$
3. **Depot departure and return (at most once per rider)**:
   $$\sum_{j \in C} x_{0jk} \le 1, \quad \sum_{i \in C} x_{i0k} \le 1 \quad \forall k \in K$$
4. **Time-window & subtour elimination (MTZ-style time propagation)**:
   $$t_{ik} + s_i + \tau_{ij} - M(1 - x_{ijk}) \le t_{jk} \quad \forall i, j \in V, i \neq j, \forall k \in K$$
   $$a_i \le t_{ik} \le b_i + w_i \quad \forall i \in C, \forall k \in K$$
5. **Rider shift & break constraints**:
   $$E_k \le t_{0k}, \quad t_{ik} + s_i + \tau_{i0} \le L_k \quad \forall i \in C, \forall k \in K$$
6. **Motorcycle Capacity Limit ($Q = 25\text{ kg}$)**:
   $$0 \le u_{ik} \le Q \quad \forall i \in V, \forall k \in K$$
   $$u_{ik} + q_j - Q(1 - x_{ijk}) \le u_{jk} \quad \forall i \in V, j \in C$$
7. **Pickup & Delivery Precedence (same rider & pickup before dropoff)**:
   $$\sum_{j \in V} x_{pjk} = \sum_{j \in V} x_{djk}, \quad t_{pk} + s_p + \tau_{pd} \le t_{dk} \quad \forall (p, d) \in P, \forall k \in K$$

---

## 3. VRP Variants in RaftarExpress
| Variant | Full Name | Operational Role at RaftarExpress |
| :--- | :--- | :--- |
| **CVRP** | Capacitated VRP | Enforces the **25 kg motorcycle payload** (and ~18-parcel volume) limit per rider. |
| **VRPTW** | VRP with Time Windows | Enforces **before-1:00 PM**, lunch/dinner, and **express SLA** delivery windows. |
| **PDP** | Pickup and Delivery Problem | Models restaurant/merchant **pickup → customer dropoff** pairs on the same rider. |
| **MDVRP** | Multi-Depot VRP | Coordinates dispatching across all **12 Lahore fulfillment hubs** simultaneously. |

---

## 4. Why VRP is NP-Hard
1. **Reduction from TSP**: When $K = 1$, $Q = \infty$, and $[a_i, b_i] = [0, \infty)$, VRP reduces directly to the **Traveling Salesperson Problem (TSP)**, which is NP-hard (decision version is NP-complete via reduction from Hamiltonian Cycle).
2. **Combinatorial Explosion**: Even for a single rider with 18 parcels, there are $18! \approx 6.4 \times 10^{15}$ possible orderings. Across $K = 800$ riders and $N = 25,000$ daily orders, exact MILP enumeration is intractable in real time — motivating **spatial/directional batching + OR-Tools Guided Local Search (GLS)** on a rolling horizon.

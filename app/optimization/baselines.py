"""Baseline routing heuristics: Rider-Chosen Order, Nearest Neighbour, and 2-Opt."""

from __future__ import annotations

from app.optimization.problem import VRPInstance, VRPSolution, evaluate_routes


def solve_rider_chosen_order(instance: VRPInstance) -> VRPSolution:
    """Simulate ad-hoc rider-chosen order (FIFO round-robin / unoptimized sequence)."""
    n_veh = len(instance.vehicles)
    routes: list[list[int]] = [[] for _ in range(n_veh)]
    loads = [0.0] * n_veh

    v_ptr = 0
    for node in range(1, len(instance.stops)):
        w = max(0.0, instance.stops[node].weight_kg)
        # Advance to a vehicle that can carry the parcel if possible
        for _ in range(n_veh):
            if loads[v_ptr] + w <= instance.vehicles[v_ptr].capacity_kg:
                break
            v_ptr = (v_ptr + 1) % n_veh
        routes[v_ptr].append(node)
        loads[v_ptr] += w
        v_ptr = (v_ptr + 1) % n_veh

    return evaluate_routes(instance, routes, "Rider-Chosen (FIFO)")


def solve_nearest_neighbour(instance: VRPInstance) -> VRPSolution:
    """Greedy capacity-respecting Nearest Neighbour constructive heuristic."""
    unvisited = set(range(1, len(instance.stops)))
    routes: list[list[int]] = []

    for veh in instance.vehicles:
        seq: list[int] = []
        cur = 0
        load = 0.0
        while unvisited:
            feasible = [
                n for n in unvisited if load + max(0.0, instance.stops[n].weight_kg) <= veh.capacity_kg
            ]
            if not feasible:
                break
            nxt = min(feasible, key=lambda n: instance.distance_m_matrix[cur][n])
            seq.append(nxt)
            unvisited.remove(nxt)
            load += max(0.0, instance.stops[nxt].weight_kg)
            cur = nxt
        routes.append(seq)

    # Append any remaining stops to the least-loaded route if capacity was tight
    for nxt in sorted(unvisited):
        best_v = min(range(len(routes)), key=lambda i: len(routes[i]))
        routes[best_v].append(nxt)

    return evaluate_routes(instance, routes, "Nearest Neighbour")


def _route_distance_m(seq: list[int], dist_mat: list[list[int]]) -> int:
    if not seq:
        return 0
    total = dist_mat[0][seq[0]] + dist_mat[seq[-1]][0]
    for i in range(len(seq) - 1):
        total += dist_mat[seq[i]][seq[i + 1]]
    return total


def solve_two_opt(instance: VRPInstance) -> VRPSolution:
    """Improve Nearest Neighbour routes using 2-Opt intra-route edge swaps."""
    nn_sol = solve_nearest_neighbour(instance)
    improved_routes: list[list[int]] = []

    for plan in nn_sol.routes:
        seq = list(plan.stop_sequence)
        if len(seq) < 4:
            improved_routes.append(seq)
            continue

        improved = True
        best_dist = _route_distance_m(seq, instance.distance_m_matrix)
        while improved:
            improved = False
            for i in range(len(seq) - 1):
                for j in range(i + 2, len(seq)):
                    cand = seq[: i + 1] + list(reversed(seq[i + 1 : j + 1])) + seq[j + 1 :]
                    cand_dist = _route_distance_m(cand, instance.distance_m_matrix)
                    if cand_dist < best_dist:
                        seq = cand
                        best_dist = cand_dist
                        improved = True
                        break
                if improved:
                    break
        improved_routes.append(seq)

    return evaluate_routes(instance, improved_routes, "Nearest Neighbour + 2-Opt")

"""Google OR-Tools VRP solver with solver-enforced prayer breaks, CVRP, VRPTW, PDP, and shifts."""

from __future__ import annotations

from ortools.constraint_solver import pywrapcp, routing_enums_pb2

from app.optimization.problem import VRPInstance, VRPSolution, evaluate_routes

FIRST_SOLUTION_MAP = {
    "PATH_CHEAPEST_ARC": routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC,
    "PARALLEL_CHEAPEST_INSERTION": routing_enums_pb2.FirstSolutionStrategy.PARALLEL_CHEAPEST_INSERTION,
    "AUTOMATIC": routing_enums_pb2.FirstSolutionStrategy.AUTOMATIC,
}

METAHEURISTIC_MAP = {
    "GUIDED_LOCAL_SEARCH": routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH,
    "SIMULATED_ANNEALING": routing_enums_pb2.LocalSearchMetaheuristic.SIMULATED_ANNEALING,
    "TABU_SEARCH": routing_enums_pb2.LocalSearchMetaheuristic.TABU_SEARCH,
    "AUTOMATIC": routing_enums_pb2.LocalSearchMetaheuristic.AUTOMATIC,
}


def solve_ortools_vrp(
    instance: VRPInstance,
    first_solution: str = "PATH_CHEAPEST_ARC",
    metaheuristic: str = "GUIDED_LOCAL_SEARCH",
    time_limit_s: int = 5,
    time_limit_ms: int | None = None,
    tw_penalty_per_min: int = 80,
    global_span_coeff: int = 0,
    enforce_hard_tw: bool = False,
    solver_label: str | None = None,
) -> VRPSolution:
    """Solve CVRP + VRPTW + PDP + Shifts + Solver-Enforced Prayer Breaks using Google OR-Tools."""
    n_nodes = len(instance.stops)
    n_vehicles = len(instance.vehicles)

    manager = pywrapcp.RoutingIndexManager(n_nodes, n_vehicles, 0)
    routing = pywrapcp.RoutingModel(manager)

    # 1. Distance objective
    def dist_cb(from_index: int, to_index: int) -> int:
        f = manager.IndexToNode(from_index)
        t = manager.IndexToNode(to_index)
        return instance.distance_m_matrix[f][t]

    dist_cb_idx = routing.RegisterTransitCallback(dist_cb)
    routing.SetArcCostEvaluatorOfAllVehicles(dist_cb_idx)

    routing.AddDimension(dist_cb_idx, 0, 250_000, True, "Distance")
    dist_dim = routing.GetDimensionOrDie("Distance")
    if global_span_coeff > 0:
        dist_dim.SetGlobalSpanCostCoefficient(global_span_coeff)

    # 2. Capacity Dimension (25 kg bike limit, scaled x100)
    def demand_cb(from_index: int) -> int:
        node = manager.IndexToNode(from_index)
        return int(round(max(0.0, instance.stops[node].weight_kg) * 100))

    demand_cb_idx = routing.RegisterUnaryTransitCallback(demand_cb)
    capacities = [int(round(v.capacity_kg * 100)) for v in instance.vehicles]
    routing.AddDimensionWithVehicleCapacity(demand_cb_idx, 0, capacities, True, "Capacity")

    # 3. Time Window, Shift & Solver-Enforced Prayer Break Dimension
    def time_cb(from_index: int, to_index: int) -> int:
        f = manager.IndexToNode(from_index)
        t = manager.IndexToNode(to_index)
        service = int(round(instance.stops[f].service_min)) if f != 0 else 0
        return service + instance.time_min_matrix[f][t]

    time_cb_idx = routing.RegisterTransitCallback(time_cb)
    max_shift = max(v.shift_end_min for v in instance.vehicles)
    routing.AddDimension(time_cb_idx, 60, max_shift + 180, False, "Time")
    time_dim = routing.GetDimensionOrDie("Time")

    for node_idx, stop in enumerate(instance.stops):
        if node_idx == 0:
            continue
        idx = manager.NodeToIndex(node_idx)
        if enforce_hard_tw:
            time_dim.CumulVar(idx).SetRange(stop.tw_start_min, stop.tw_end_min)
        else:
            time_dim.CumulVar(idx).SetRange(stop.tw_start_min, max_shift + 180)
            if tw_penalty_per_min > 0:
                penalty = tw_penalty_per_min * (3 if stop.is_express else 1)
                time_dim.SetCumulVarSoftUpperBound(idx, stop.tw_end_min, penalty)

    node_visit_transit = [int(round(s.service_min)) for s in instance.stops]
    for v_idx, veh in enumerate(instance.vehicles):
        start_idx = routing.Start(v_idx)
        end_idx = routing.End(v_idx)
        time_dim.CumulVar(start_idx).SetRange(veh.shift_start_min, veh.shift_start_min + 30)
        time_dim.CumulVar(end_idx).SetRange(veh.shift_start_min, veh.shift_end_min + 120)
        if veh.has_prayer_break:
            break_iv = routing.solver().FixedDurationIntervalVar(
                veh.break_start_min,
                veh.break_start_min + 20,
                veh.break_duration_min,
                False,
                f"prayer_break_{v_idx}",
            )
            time_dim.SetBreakIntervalsOfVehicle([break_iv], v_idx, node_visit_transit)

    # 4. Pickup & Delivery Precedence
    for p_node, d_node in instance.pickup_delivery_pairs:
        p_idx = manager.NodeToIndex(p_node)
        d_idx = manager.NodeToIndex(d_node)
        routing.AddPickupAndDelivery(p_idx, d_idx)
        routing.solver().Add(routing.VehicleVar(p_idx) == routing.VehicleVar(d_idx))
        routing.solver().Add(time_dim.CumulVar(p_idx) <= time_dim.CumulVar(d_idx))

    # 5. Search Parameters
    params = pywrapcp.DefaultRoutingSearchParameters()
    params.first_solution_strategy = FIRST_SOLUTION_MAP.get(
        first_solution, routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
    )
    params.local_search_metaheuristic = METAHEURISTIC_MAP.get(
        metaheuristic, routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
    )
    if time_limit_ms is not None:
        params.time_limit.FromMilliseconds(time_limit_ms)
    else:
        params.time_limit.seconds = time_limit_s

    solution = routing.SolveWithParameters(params)
    if solution is None:
        return evaluate_routes(instance, [[] for _ in range(n_vehicles)], solver_label or "OR-Tools (No Solution)")

    routes: list[list[int]] = []
    for v_idx in range(n_vehicles):
        seq: list[int] = []
        idx = routing.Start(v_idx)
        while not routing.IsEnd(idx):
            node = manager.IndexToNode(idx)
            if node != 0:
                seq.append(node)
            idx = solution.Value(routing.NextVar(idx))
        routes.append(seq)

    label = solver_label or f"OR-Tools ({first_solution} + {metaheuristic})"
    return evaluate_routes(instance, routes, label)

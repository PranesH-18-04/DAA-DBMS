"""
Min-Cost Max-Flow (MCMF) Seat Allocation Simulator (DAA module).

Models campus placement matching as a bipartite flow network:
- Source S -> each student i (capacity = 1, cost = 0)
- Student i -> Role j (ONLY if student i is eligible for role j and open_seats[j] > 0):
    capacity = 1, integer cost = SCALE - round(probability_ij * SCALE)
- Role j -> Sink T (capacity = open_seats[j], cost = 0)

Using Successive Shortest Paths (Dijkstra with Johnson node potentials + min-heap),
every augmenting path finds a maximum-cardinality allocation while minimizing
sum(cost), which strictly maximizes sum(probability_ij) across matched pairs.

Time Complexity: O(F * E log V), where V = S + R + 2, E <= S*R + S + R,
and F <= min(S, sum(open_seats)).
"""
from __future__ import annotations

import heapq
from dataclasses import dataclass
from typing import Any

COST_SCALE = 10_000
INF = 10**18


@dataclass
class _Edge:
    to: int
    rev: int
    cap: int
    cost: int


@dataclass(frozen=True)
class CandidateEdge:
    student_idx: int
    role_idx: int
    probability: float


def solve_mcmf_allocation(
    *,
    students: list[dict[str, Any]],
    roles: list[dict[str, Any]],
    eligible_edges: list[CandidateEdge],
) -> dict[str, Any]:
    """
    Pure simulation solver: never touches the database.

    Parameters:
    - `students`: list of student metadata dicts (index `0..len(students)-1`)
    - `roles`: list of role metadata dicts including `"open_seats"` (index `0..len(roles)-1`)
    - `eligible_edges`: pre-filtered eligible `(student_idx, role_idx, probability)` pairs
    """
    n_students = len(students)
    n_roles = len(roles)

    if n_students == 0 or n_roles == 0:
        return {
            "matched_pairs": [],
            "total_matched": 0,
            "total_utility": 0.0,
            "unplaced_students": list(students),
            "unfilled_seats": [
                {
                    **r,
                    "filled": 0,
                    "remaining": max(0, int(r.get("open_seats", 0))),
                }
                for r in roles
                if int(r.get("open_seats", 0)) > 0
            ],
        }

    src = 0
    stu_offset = 1
    role_offset = 1 + n_students
    sink = 1 + n_students + n_roles
    num_nodes = sink + 1

    graph: list[list[_Edge]] = [[] for _ in range(num_nodes)]

    def add_edge(u: int, v: int, cap: int, cost: int) -> int:
        fwd = _Edge(to=v, rev=len(graph[v]), cap=cap, cost=cost)
        bwd = _Edge(to=u, rev=len(graph[u]), cap=0, cost=-cost)
        graph[u].append(fwd)
        graph[v].append(bwd)
        return len(graph[u]) - 1

    for i in range(n_students):
        add_edge(src, stu_offset + i, 1, 0)

    seat_caps = [max(0, int(r.get("open_seats", 0))) for r in roles]
    for j, cap in enumerate(seat_caps):
        if cap > 0:
            add_edge(role_offset + j, sink, cap, 0)

    # Track forward student->role edges so we can read exact matches afterward
    tracked_edges: list[tuple[int, int, int, float]] = []
    for ce in eligible_edges:
        if seat_caps[ce.role_idx] <= 0:
            continue
        prob = max(0.0, min(1.0, float(ce.probability)))
        cost = max(0, COST_SCALE - round(prob * COST_SCALE))
        u = stu_offset + ce.student_idx
        v = role_offset + ce.role_idx
        edge_idx = add_edge(u, v, 1, cost)
        tracked_edges.append((ce.student_idx, ce.role_idx, edge_idx, prob))

    # All initial edge costs are >= 0, so zero-initialized potentials are valid
    potentials = [0] * num_nodes
    prev_node = [-1] * num_nodes
    prev_edge = [-1] * num_nodes

    while True:
        dist = [INF] * num_nodes
        dist[src] = 0
        pq: list[tuple[int, int]] = [(0, src)]

        while pq:
            d, u = heapq.heappop(pq)
            if d > dist[u]:
                continue
            for idx, edge in enumerate(graph[u]):
                if edge.cap <= 0:
                    continue
                nd = d + edge.cost + potentials[u] - potentials[edge.to]
                if nd < dist[edge.to]:
                    dist[edge.to] = nd
                    prev_node[edge.to] = u
                    prev_edge[edge.to] = idx
                    heapq.heappush(pq, (nd, edge.to))

        if dist[sink] == INF:
            break

        for v in range(num_nodes):
            if dist[v] < INF:
                potentials[v] += dist[v]

        # All capacities from SRC->student and student->role are 1, so bottleneck = 1
        cur = sink
        while cur != src:
            p = prev_node[cur]
            e_idx = prev_edge[cur]
            edge = graph[p][e_idx]
            edge.cap -= 1
            graph[cur][edge.rev].cap += 1
            cur = p

    matched_pairs: list[dict[str, Any]] = []
    placed_students: set[int] = set()
    filled_by_role = [0] * n_roles
    total_utility = 0.0

    for stu_idx, role_idx, edge_idx, prob in tracked_edges:
        edge = graph[stu_offset + stu_idx][edge_idx]
        if edge.cap == 0:
            placed_students.add(stu_idx)
            filled_by_role[role_idx] += 1
            total_utility += prob
            matched_pairs.append(
                {
                    "student": students[stu_idx],
                    "role": roles[role_idx],
                    "probability": round(prob, 4),
                    "chance_pct": round(prob * 100.0, 1),
                }
            )

    matched_pairs.sort(key=lambda m: (-m["probability"], m["role"]["role_id"], m["student"]["roll_number"]))
    unplaced_students = [s for i, s in enumerate(students) if i not in placed_students]
    unfilled_seats = []
    for j, r in enumerate(roles):
        cap = seat_caps[j]
        rem = max(0, cap - filled_by_role[j])
        if rem > 0:
            unfilled_seats.append({**r, "filled": filled_by_role[j], "remaining": rem})

    return {
        "matched_pairs": matched_pairs,
        "total_matched": len(matched_pairs),
        "total_utility": round(total_utility, 4),
        "unplaced_students": unplaced_students,
        "unfilled_seats": unfilled_seats,
    }

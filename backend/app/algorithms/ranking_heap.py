"""
Top-k Ranking using a Fixed-Size Min-Heap (DAA module).

Selects the top-k highest-scoring items from n candidates in O(n log k) time and
O(k) auxiliary space without sorting all n items (O(n log n)).

Tie-breaking:
- Primary criterion: higher `key(item)` wins.
- Deterministic tie-breaker: lower `tie_breaker(item)` (e.g. role_id or title)
  wins when primary scores are equal, implemented by storing a negated tie key
  in the min-heap tuple so the weakest item on ties is evicted first.
"""
from __future__ import annotations

import heapq
from collections.abc import Callable, Iterable
from functools import total_ordering
from typing import TypeVar

T = TypeVar("T")


def top_k_ranked(
    items: Iterable[T],
    k: int,
    *,
    key: Callable[[T], float],
    tie_breaker: Callable[[T], int | str] | None = None,
) -> list[T]:
    """
    Return the top-k items ordered descending by `key(item)`.

    Edge cases:
    - k <= 0 -> returns []
    - empty input -> returns []
    - k >= n -> returns all n items sorted descending
    """
    if k <= 0:
        return []

    min_heap: list[tuple[float, object, int, T]] = []
    for idx, item in enumerate(items):
        score = float(key(item))
        # In Python's min-heap, smaller tuple compares as "worse" (evicted first).
        # To prefer smaller tie_breaker values (e.g. smaller role_id), we invert the
        # eviction order using negative index/numeric wrapper when possible.
        tie_val = tie_breaker(item) if tie_breaker is not None else idx
        heap_tie = _InvertSortOrder(tie_val)
        entry = (score, heap_tie, -idx, item)

        if len(min_heap) < k:
            heapq.heappush(min_heap, entry)
        elif entry > min_heap[0]:
            heapq.heapreplace(min_heap, entry)

    # Sort only the final k elements descending by (score, tie_val asc)
    min_heap.sort(key=lambda entry: (entry[0], entry[1], entry[2]), reverse=True)
    return [entry[3] for entry in min_heap]


@total_ordering
class _InvertSortOrder:
    """Helper wrapper so smaller tie-breaker keys beat larger ones on exact score ties."""

    __slots__ = ("value",)

    def __init__(self, value: int | str) -> None:
        self.value = value

    def __lt__(self, other: _InvertSortOrder) -> bool:
        return self.value > other.value

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, _InvertSortOrder):
            return NotImplemented
        return self.value == other.value

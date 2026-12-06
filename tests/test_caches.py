"""Fast behavioral and edge-case tests for the core cache policies."""

import math
import time

import pytest

from src.caches import LFUCache, LRUCache, SmartCache
from src.simulator import run_benchmark


CACHE_TYPES = (LRUCache, LFUCache, SmartCache)


@pytest.mark.parametrize("cache_type", CACHE_TYPES)
@pytest.mark.parametrize("capacity", [0, -5])
def test_invalid_capacity_raises(cache_type, capacity):
    with pytest.raises(ValueError):
        cache_type(capacity)


@pytest.mark.parametrize("cache_type", CACHE_TYPES)
def test_capacity_one_hits_misses_and_evictions(cache_type):
    cache = cache_type(1)
    assert cache.access("a") is False
    assert cache.access("a") is True
    assert cache.access("b") is False
    assert len(cache.snapshot()["items"]) == 1
    assert cache.snapshot()["evictions"] == 1
    assert cache.access("b") is True


@pytest.mark.parametrize("cache_type", CACHE_TYPES)
def test_duplicate_updates_do_not_evict_or_grow(cache_type):
    cache = cache_type(2)
    cache.put("a", 1)
    cache.put("b", 2)
    cache.put("a", 10)
    assert cache.access("a") is True
    assert len(cache.snapshot()["items"]) == 2
    assert cache.snapshot()["evictions"] == 0
    if cache_type is LRUCache:
        assert cache.snapshot()["items"][-1] == ("a", 10)
    elif cache_type is LFUCache:
        assert cache.snapshot()["items"]["a"]["value"] == 10
    else:
        assert dict(cache.snapshot()["items"])["a"] == 10


def test_lru_evicts_least_recently_used():
    cache = LRUCache(2)
    cache.access("a")
    cache.access("b")
    cache.access("a")
    cache.access("c")
    assert set(dict(cache.snapshot()["items"])) == {"a", "c"}


def test_lfu_evicts_least_frequent_then_lru_tie():
    cache = LFUCache(3)
    for key in ("a", "b", "c"):
        cache.access(key)
    cache.access("a")  # a is now more frequent
    cache.access("b")  # b and c tie; c is older in its frequency bucket
    cache.access("d")
    assert set(cache.snapshot()["items"]) == {"a", "b", "d"}


def test_smart_invariants_after_every_access():
    cache = SmartCache(3, seed=9)
    trace = ["a", "b", "c", "a", "d", "b", "e", "c"] * 10
    for key in trace:
        cache.access(key)
        assert math.isclose(cache.w_lru + cache.w_lfu, 1.0, abs_tol=1e-12)
        assert 0.01 <= cache.w_lru <= 0.99
        assert 0.01 <= cache.w_lfu <= 0.99
        assert len(cache.h_lru) <= cache.capacity
        assert len(cache.h_lfu) <= cache.capacity
        assert len(cache.values) <= cache.capacity


def test_smart_runs_are_reproducible():
    trace = [f"key-{i % (7 if i % 31 else 30)}" for i in range(2000)]
    outcomes = []
    for _ in range(2):
        cache = SmartCache(8, seed=123)
        for key in trace:
            cache.access(key)
        outcomes.append((cache.hit_rate, cache.evictions, cache.w_lru, cache.w_lfu))
    assert outcomes[0] == outcomes[1]


def test_reset_clears_state_and_restores_weights():
    cache = SmartCache(2)
    for key in ("a", "b", "c", "a", "d", "b"):
        cache.access(key)
    cache.reset()
    assert not cache.values and not cache.h_lru and not cache.h_lfu
    assert (cache.hits, cache.misses, cache.evictions) == (0, 0, 0)
    assert (cache.w_lru, cache.w_lfu) == (0.5, 0.5)
    assert cache.snapshot()["items"] == []


def test_smart_adapts_to_popular_scan():
    result = run_benchmark("popular_plus_scan") ["final_stats"]
    assert result["smart"]["w_lfu"] > 0.75
    assert result["smart"]["hit_rate"] > result["lru"]["hit_rate"]


def test_smart_adapts_to_shifting_trends():
    result = run_benchmark("shifting_trends")["final_stats"]
    assert result["smart"]["w_lru"] > 0.75
    assert result["smart"]["hit_rate"] > result["lfu"]["hit_rate"]


def test_smart_beats_both_on_mixed_phases():
    result = run_benchmark("mixed_phases")["final_stats"]
    assert result["smart"]["hit_rate"] > result["lru"]["hit_rate"]
    assert result["smart"]["hit_rate"] > result["lfu"]["hit_rate"]


def test_smart_10000_accesses_under_one_second():
    cache = SmartCache(50, seed=42)
    start = time.perf_counter()
    for i in range(10_000):
        cache.access(f"item-{(i * 17) % 173}")
    assert time.perf_counter() - start < 1.0

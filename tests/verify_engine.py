"""Six-scenario verification runner, also callable from a future API."""

from __future__ import annotations

import math
from pathlib import Path
import sys
import time

# Allow both `python -m tests.verify_engine` and the requested direct-file run.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.caches import LFUCache, LRUCache, SmartCache
from src.simulator import run_benchmark


def _check(name, summary, check):
    start = time.perf_counter()
    try:
        passed, detail = check()
    except Exception as exc:  # Keep reporting the remaining scenarios too.
        passed, detail = False, f"Unexpected error: {type(exc).__name__}: {exc}"
    return {"name": name, "status": "PASS" if passed else "FAIL",
            "passed": bool(passed), "latency_ms": round((time.perf_counter() - start) * 1000, 3),
            "summary": detail or summary}


def run_verification_suite() -> dict:
    """Run six independent checks and return JSON-serializable results."""
    results = []

    def workload(name):
        return run_benchmark(name)["final_stats"]

    def popular():
        stats = workload("popular_plus_scan")
        ok = stats["smart"]["w_lfu"] > .75 and stats["smart"]["hit_rate"] > stats["lru"]["hit_rate"]
        return ok, (f"w_lfu={stats['smart']['w_lfu']:.3f}; SmartCache hit rate "
                    f"{stats['smart']['hit_rate']:.1%} vs. LRU {stats['lru']['hit_rate']:.1%}.")
    results.append(_check("Popular + Scan Resistance",
        "SmartCache should trust LFU and beat LRU.", popular))

    def trends():
        stats = workload("shifting_trends")
        ok = stats["smart"]["w_lru"] > .75 and stats["smart"]["hit_rate"] > stats["lfu"]["hit_rate"]
        return ok, (f"w_lru={stats['smart']['w_lru']:.3f}; SmartCache hit rate "
                    f"{stats['smart']['hit_rate']:.1%} vs. LFU {stats['lfu']['hit_rate']:.1%}.")
    results.append(_check("Changing Trends Adaptation",
        "SmartCache should trust LRU and beat LFU.", trends))

    def mixed():
        stats = workload("mixed_phases")
        ok = all(stats["smart"]["hit_rate"] > stats[p]["hit_rate"] for p in ("lru", "lfu"))
        return ok, (f"SmartCache {stats['smart']['hit_rate']:.1%}; LRU "
                    f"{stats['lru']['hit_rate']:.1%}; LFU {stats['lfu']['hit_rate']:.1%}.")
    results.append(_check("Real-World Phase Shifts",
        "SmartCache should beat both fixed policies overall.", mixed))

    def viral():
        result = run_benchmark("viral_spike")
        stats, checkpoints = result["final_stats"], result["checkpoints"]
        # The first recovery window includes the unavoidable switch back to
        # baseline keys; check the following full window for recovery.
        recovery = next((c["smart_hit_rate"] for c in checkpoints if c["step"] >= 2000), 0)
        ok = stats["smart"]["hit_rate"] >= .90 and recovery >= .90
        return ok, (f"Overall SmartCache hit rate {stats['smart']['hit_rate']:.1%}; "
                    f"recovery window {recovery:.1%} after the baseline returns.")
    results.append(_check("Viral Traffic Spike",
        "SmartCache should keep a high hit rate and recover after the burst.", viral))

    def tiny_reset():
        cache = SmartCache(1, seed=5)
        cache.access("a")
        cache.access("a")
        cache.access("b")
        good_capacity = len(cache.values) == 1 and cache.evictions == 1
        cache.reset()
        reset_ok = (not cache.values and not cache.h_lru and not cache.h_lfu and
                     (cache.hits, cache.misses, cache.evictions) == (0, 0, 0) and
                     cache.w_lru == cache.w_lfu == .5)
        invalid_ok = True
        for capacity in (0, -5):
            try:
                SmartCache(capacity)
                invalid_ok = False
            except ValueError:
                pass
        return good_capacity and reset_ok and invalid_ok, "Capacity-one accesses, reset, and invalid-capacity guards checked."
    results.append(_check("Tiny Cache & Reset Safety",
        "Capacity one, repeated keys, reset, and invalid capacities should be safe.", tiny_reset))

    def stress():
        cache = SmartCache(50, seed=42)
        start = time.perf_counter()
        for i in range(10_000):
            cache.access(f"item-{(i * 17) % 173}")
        elapsed = time.perf_counter() - start
        weights_ok = (math.isclose(cache.w_lru + cache.w_lfu, 1.0, abs_tol=1e-12) and
                      .01 <= cache.w_lru <= .99 and .01 <= cache.w_lfu <= .99)
        bounded = (len(cache.values) <= cache.capacity and
                   len(cache.h_lru) <= cache.capacity and len(cache.h_lfu) <= cache.capacity)
        return elapsed < 1.0 and weights_ok and bounded, (
            f"10,000 accesses in {elapsed * 1000:.2f} ms; weights and cache/ghost bounds "
            f"{'hold' if weights_ok and bounded else 'failed'}.")
    results.append(_check("High-Speed Stress Check",
        "10,000 accesses should finish under one second with all bounds intact.", stress))

    return {"passed": all(item["passed"] for item in results),
            "total": len(results), "passed_count": sum(item["passed"] for item in results),
            "scenarios": results}


if __name__ == "__main__":
    report = run_verification_suite()
    print("SmartCache Engine Verification")
    print("=" * 86)
    for item in report["scenarios"]:
        print(f"{item['status']:<4}  {item['name']:<32} {item['latency_ms']:>9.3f} ms  {item['summary']}")
    print("-" * 86)
    print(f"{report['passed_count']}/{report['total']} scenarios passed")
    raise SystemExit(0 if report["passed"] else 1)

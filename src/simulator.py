"""Run identical workloads against LRU, LFU, and adaptive SmartCache."""

from __future__ import annotations

from .caches import LRUCache, LFUCache, SmartCache
from .workloads import WORKLOADS


def run_benchmark(workload_name, capacity=20, total_requests=3000,
                  window_size=100, seed=42):
    if workload_name not in WORKLOADS:
        raise ValueError(f"unknown workload {workload_name!r}; choose from {', '.join(WORKLOADS)}")
    if window_size < 1:
        raise ValueError("window_size must be at least 1")
    requests, phases = WORKLOADS[workload_name](total_requests, capacity, seed)
    caches = {"lru": LRUCache(capacity), "lfu": LFUCache(capacity),
              "smart": SmartCache(capacity, seed=seed)}
    checkpoints = []
    previous_hits = {name: 0 for name in caches}
    for index, key in enumerate(requests, start=1):
        for cache in caches.values():
            cache.access(key)
        if index % window_size == 0 or index == len(requests):
            start = max(0, index - window_size)
            count = index - start
            rates = {name: (cache.hits - previous_hits[name]) / count
                     for name, cache in caches.items()}
            checkpoints.append({"step": index, "lru_hit_rate": rates["lru"],
                "lfu_hit_rate": rates["lfu"], "smart_hit_rate": rates["smart"],
                "w_lru": caches["smart"].w_lru, "w_lfu": caches["smart"].w_lfu})
            previous_hits = {name: cache.hits for name, cache in caches.items()}
    final = {name: cache.stats() for name, cache in caches.items()}
    smart = caches["smart"]
    final["smart"].update({"w_lru": smart.w_lru, "w_lfu": smart.w_lfu,
                           "lru_regrets": smart.lru_regrets,
                           "lfu_regrets": smart.lfu_regrets})
    return {"workload": workload_name, "capacity": capacity,
            "total_requests": len(requests), "final_stats": final,
            "checkpoints": checkpoints, "phases": phases}


def main():
    print(f"{'Workload':<22} {'LRU':>8} {'LFU':>8} {'Smart':>8} {'w_lru':>8} {'w_lfu':>8}")
    print("-" * 66)
    results = {}
    for name in WORKLOADS:
        result = run_benchmark(name)
        results[name] = result
        stats = result["final_stats"]
        smart = stats["smart"]
        print(f"{name:<22} {stats['lru']['hit_rate']:>7.1%} {stats['lfu']['hit_rate']:>7.1%} "
              f"{smart['hit_rate']:>7.1%} {smart['w_lru']:>7.3f} {smart['w_lfu']:>7.3f}")
    mixed = results["mixed_phases"]["final_stats"]
    if not (mixed["smart"]["hit_rate"] > mixed["lru"]["hit_rate"] and
            mixed["smart"]["hit_rate"] > mixed["lfu"]["hit_rate"]):
        print("WARNING: SmartCache did not beat both fixed policies on mixed_phases.")


if __name__ == "__main__":
    main()

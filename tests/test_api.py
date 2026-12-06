"""Flask route checks for the SmartCache dashboard API."""

from pathlib import Path

import pytest

from server import app, playground


@pytest.fixture()
def client():
    app.config.update(TESTING=True)
    playground.reset(8)
    with app.test_client() as test_client:
        yield test_client


def test_dashboard_and_scripts_are_served_without_unsafe_dom_api(client):
    response = client.get("/")
    assert response.status_code == 200
    for label in ("SmartCache", "Live Race", "Playground", "Auto Checks"):
        assert label in response.get_data(as_text=True)
    script = client.get("/web/app.js")
    assert script.status_code == 200
    assert "innerHTML" not in script.get_data(as_text=True)
    assert response.headers["Cache-Control"] == "no-store, no-cache, must-revalidate, max-age=0"
    styles = client.get("/web/styles.css").get_data(as_text=True).lower()
    for color in ("#2f4454", "#2e151b", "#da7b93", "#376e6f", "#1c3334", "#5fb3b3"):
        assert color in styles


def test_workloads_lists_all_four_presets(client):
    response = client.get("/api/workloads")
    assert response.status_code == 200
    items = response.get_json()["workloads"]
    assert {item["id"] for item in items} == {
        "mixed_phases", "popular_plus_scan", "shifting_trends", "viral_spike"}


def test_simulate_returns_stats_and_rejects_invalid_capacity(client):
    response = client.post("/api/simulate", json={"workload": "mixed_phases", "total_requests": 300})
    assert response.status_code == 200
    data = response.get_json()
    assert data["final_stats"]["smart"]["hit_rate"] > 0
    assert data["checkpoints"]
    assert data["phases"]
    for capacity in (0, 500):
        invalid = client.post("/api/simulate", json={"capacity": capacity})
        assert invalid.status_code == 400
        assert "error" in invalid.get_json()


def test_playground_actions_and_empty_custom_key(client):
    response = client.post("/api/playground/action", json={"action": "reset", "capacity": 8})
    assert response.status_code == 200
    assert response.get_json()["capacity"] == 8
    for action in ("popular_burst", "scan_attack", "new_trend"):
        response = client.post("/api/playground/action", json={"action": action})
        assert response.status_code == 200
        data = response.get_json()
        assert set(data["caches"]) == {"smart", "lru", "lfu"}
        assert data["events"]
    custom = client.post("/api/playground/action", json={"action": "custom_key", "key": "user-key"})
    assert custom.status_code == 200
    empty = client.post("/api/playground/action", json={"action": "custom_key", "key": "  "})
    assert empty.status_code == 400
    state = client.get("/api/playground/state")
    assert state.status_code == 200
    assert len(state.get_json()["events"]) <= 10


def test_verify_runs_all_six_scenarios(client):
    response = client.post("/api/verify", json={})
    assert response.status_code == 200
    report = response.get_json()
    assert report["total"] == 6
    assert report["passed_count"] == 6
    assert report["passed"] is True
    assert all(item["passed"] and item["latency_ms"] >= 0 for item in report["scenarios"])


def test_playground_attacks_shift_smartcache_trust(client):
    client.post("/api/playground/action", json={"action": "reset", "capacity": 8})
    for _ in range(2):
        response = client.post("/api/playground/action", json={"action": "scan_attack"})
    assert response.get_json()["smart"]["w_lfu"] > 0.55
    assert response.get_json()["lru_regrets"] > 0
    assert response.get_json()["evicted"]
    assert response.get_json()["last_changed_keys"]

    client.post("/api/playground/action", json={"action": "reset", "capacity": 8})
    for _ in range(2):
        response = client.post("/api/playground/action", json={"action": "new_trend"})
    assert response.get_json()["smart"]["w_lru"] > 0.55
    assert response.get_json()["lfu_regrets"] > 0

import json
import re
from pathlib import Path


WORKFLOW = Path(__file__).resolve().parents[1] / "n8n/workflows/shadow_mode.json"


def test_workflow_github_access_is_readonly():
    source = WORKFLOW.read_text(encoding="utf-8")
    nodes = json.loads(source)["nodes"]
    github_requests = [node for node in nodes if "api.github.com" in node["parameters"].get("url", "")]

    assert len(github_requests) == 3
    for node in github_requests:
        assert node["type"] == "n8n-nodes-base.httpRequest"
        assert node["parameters"]["method"] == "GET"
        assert node["onError"] == "continueRegularOutput"
        assert node["parameters"]["genericAuthType"] == "httpHeaderAuth"
        assert "httpHeaderAuth" in node["credentials"]
    assert not any("github" in node["type"].lower() for node in nodes)
    assert not re.search(r"(?:ghp_|gho_|github_pat_|gsk_)[A-Za-z0-9_]+", source)


def test_workflow_connects_both_schedules_to_predictor():
    workflow = json.loads(WORKFLOW.read_text(encoding="utf-8"))
    nodes = workflow["nodes"]
    connections = workflow["connections"]
    schedules = [node for node in nodes if node["type"] == "n8n-nodes-base.scheduleTrigger"]
    intervals = [node["parameters"]["rule"]["interval"][0] for node in schedules]
    assert {"field": "minutes", "minutesInterval": 30} in intervals
    assert any(rule["field"] == "days" and rule["daysInterval"] == 1 for rule in intervals)

    def reachable(name):
        visited, pending = set(), [name]
        while pending:
            current = pending.pop()
            if current in visited:
                continue
            visited.add(current)
            for output in connections.get(current, {}).get("main", []):
                pending.extend(link["node"] for link in output)
        return visited

    request_specs = {
        "/shadow/run": "POST",
        "/shadow/pending_ground_truth?limit=50": "GET",
        "/shadow/ground_truth": "POST",
    }
    branches = [reachable(schedule["name"]) for schedule in schedules]
    for path, method in request_specs.items():
        request, = [node for node in nodes if path in node["parameters"].get("url", "")]
        assert sum(request["name"] in branch for branch in branches) == 1
        assert request["parameters"]["method"] == method
        assert "$env.PREDICTOR_URL" in request["parameters"]["url"]
        assert "http://localhost:8000" in request["parameters"]["url"]
        assert request["parameters"]["sendHeaders"] is True
        assert {"name": "X-Predictor-Token", "value": "={{ $env.PREDICTOR_TOKEN || '' }}"} in (
            request["parameters"]["headerParameters"]["parameters"]
        )


def test_noauth_workflow_is_readonly_and_has_no_credentials():
    path = WORKFLOW.parent / "shadow_mode_noauth.json"
    source = path.read_text(encoding="utf-8")
    nodes = json.loads(source)["nodes"]
    github_requests = [node for node in nodes if "api.github.com" in node["parameters"].get("url", "")]
    assert len(github_requests) == 3
    for node in github_requests:
        assert node["parameters"]["method"] == "GET"
        assert node["onError"] == "continueRegularOutput"
        assert node["parameters"]["authentication"] == "none"
    for path in (WORKFLOW, path):
        recent, = [node for node in json.loads(path.read_text(encoding="utf-8"))["nodes"]
                   if node["name"] == "Read recent issues"]
        assert "per_page=100" in recent["parameters"]["url"]
    assert not any("credentials" in node for node in nodes)
    assert not re.search(r"(?:ghp_|gho_|github_pat_|gsk_)[A-Za-z0-9_]+", source)

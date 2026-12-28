"""The two reviewed maintenance paths must not authorize any other finding."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
import tomllib
from dataclasses import replace
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts/check_maintenance.py"
SPEC = importlib.util.spec_from_file_location("prisoma_maintenance", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
M = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = M
SPEC.loader.exec_module(M)


def fixture(review):
    node = {"name": review.package, "version": review.version}
    info = {
        "id": review.advisory,
        "informational": "unmaintained",
        "package": review.package,
        "withdrawn": None,
        "cvss": None,
    }
    diagnostic = {
        "type": "diagnostic",
        "fields": {
            "severity": "error",
            "code": "unmaintained",
            "advisory": info,
            "graphs": [{"Krate": node}],
        },
    }
    summary = {
        "type": "summary",
        "fields": {
            key: {"errors": int(key == "advisories")}
            for key in ("advisories", "bans", "licenses", "sources")
        },
    }
    return diagnostic, summary


def report(*events):
    return b"\n".join(json.dumps(e).encode() for e in events)


@pytest.mark.parametrize("name", M.REVIEWS)
def test_review_is_per_graph_and_retains_the_original_policy(name):
    review = M.REVIEWS[name]
    text = M.POLICY.read_text(encoding="utf-8")
    scoped = tomllib.loads(M.scoped(text, review))
    source = tomllib.loads(text)
    assert scoped["advisories"]["ignore"].pop(0) == review.advisory
    assert scoped == source
    assert all(r.advisory not in text for r in M.REVIEWS.values())
    finding, summary = fixture(review)
    raw = report(finding, summary)
    M.check_report(1, raw, review)
    for code in (0, 2, -9):
        with pytest.raises(ValueError):
            M.check_report(code, raw, review)
    for other in M.REVIEWS.values():
        if other != review:
            with pytest.raises(ValueError):
                M.check_report(1, raw, other)
    for invalid in (
        report(finding),
        report(summary),
        report(finding, finding, summary),
    ):
        with pytest.raises(ValueError):
            M.check_report(1, invalid, review)


@pytest.mark.parametrize(
    "key",
    [
        "reclassified",
        "new_id",
        "version",
        "package",
        "cvss",
        "withdrawn",
        "second_error",
        "license",
        "warning",
    ],
)
def test_changed_or_additional_finding_stops_the_gate(key):
    review = M.REVIEWS["viewer"]
    finding, summary = fixture(review)
    fields = finding["fields"]
    info = fields["advisory"]
    if key == "reclassified":
        info["informational"] = None
    elif key == "new_id":
        info["id"] = "unreviewed"
    elif key == "version":
        fields["graphs"][0]["Krate"]["version"] = "0.5.0"
    elif key == "package":
        info["package"] = "other"
    elif key in ("cvss", "withdrawn"):
        info[key] = "present"
    elif key == "second_error":
        summary["fields"]["advisories"]["errors"] += 1
    elif key == "license":
        summary["fields"]["licenses"]["errors"] += 1
    elif key == "warning":
        fields["severity"] = "warning"
    with pytest.raises(ValueError):
        M.check_report(1, report(finding, summary), review)


def test_paths_bind_sources_features_versions_and_every_transitive_route():
    review = M.REVIEWS["viewer"]
    leaf = {
        "id": "a",
        "name": review.package,
        "version": review.version,
        "source": "registry",
    }
    consumer = {"id": "b", "name": "consumer", "version": "1", "source": "registry"}
    parent = {"id": "c", "name": "application", "version": "2", "source": "registry"}
    graph = [
        {"id": "a", "features": [], "dependencies": []},
        {"id": "b", "features": ["one"], "dependencies": ["a"]},
        {"id": "c", "features": [], "dependencies": ["b"]},
    ]
    data = {
        "workspace_members": ["c"],
        "packages": [leaf, consumer, parent],
        "resolve": {"nodes": graph},
    }
    lines = M.paths(data, review)
    assert len(lines) == 3
    review = replace(
        review, path_digest=hashlib.sha256("\n".join(lines).encode()).hexdigest()
    )
    graph.reverse()
    M.check_paths(data, review)
    for obj, field, replacement in (
        (leaf, "version", "0.5"),
        (consumer, "version", "2"),
        (parent, "source", "local"),
        (graph[1], "features", ["two"]),
        (graph[0], "dependencies", ["a", "b"]),
    ):
        original, obj[field] = obj[field], replacement
        with pytest.raises(ValueError):
            M.check_paths(data, review)
        obj[field] = original
    M.check_paths(data, review)


def test_lean_default_excludes_the_viewer_and_spatial_adapter():
    default = "pid-bridge v0.9.0\npid-sim v0.9.0\n"
    M.check_default(default)
    for extra in ("pid-rerun", "humantime", "chrono", "rstar", "heapless"):
        with pytest.raises(ValueError):
            M.check_default(default + extra + " v1")
    with pytest.raises(ValueError):
        M.check_default("")

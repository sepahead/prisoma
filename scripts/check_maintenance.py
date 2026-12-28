"""Run cargo-deny with two separate, path-bound maintenance reviews.

The committed deny.toml stays strict. First require the exact unfiltered notice
and no other error. Then rerun all four checks with only that ID added to a
private, short-lived config. No reviewed path touches NCP 2 loop capture.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
import tomllib
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / "deny.toml"


@dataclass(frozen=True)
class Review:
    manifest: str
    package: str
    version: str
    advisory: str
    path_digest: str
    features: tuple[str, ...] = ()


REVIEWS = {
    "viewer": Review(
        "Cargo.toml",
        "chrono",
        "0.4.46",
        "RUSTSEC-2026-0543",
        "f5705b1e36153964fb80cc7b6237c8d1037cbf2d6cdef4acacdce3b0b115f6e2",
        ("--all-features",),
    ),
    "observer": Review(
        "crates/ncp-observer/Cargo.toml",
        "humantime",
        "2.4.0",
        "RUSTSEC-2026-0542",
        "e6d7ae11fb94afd915bb8687ac87a78aa14d2b62ee911d03ef4b3674e9c7b867",
    ),
}


def require(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


def paths(meta: dict, review: Review) -> list[str]:
    """Each selected package, source, feature set and edge back to its consumers."""
    packages = {p["id"]: p for p in meta["packages"]}
    graph = {n["id"]: n for n in meta["resolve"]["nodes"]}
    require(
        len(packages) == len(meta["packages"])
        and len(graph) == len(meta["resolve"]["nodes"]),
        "duplicate package identity",
    )
    (leaf,) = [key for key, p in packages.items() if p["name"] == review.package]
    require(
        leaf in graph and packages[leaf]["version"] == review.version,
        "unreviewed version",
    )
    ancestors = {leaf}
    while True:
        parents = {
            i for i, n in graph.items() if ancestors.intersection(n["dependencies"])
        }
        if parents <= ancestors:
            break
        ancestors.update(parents)
    require(
        bool(ancestors.intersection(meta["workspace_members"])), "unconnected review"
    )

    def label(key: str) -> str:
        p = packages[key]
        return f"{p['name']}@{p['version']}"

    require(
        len(set(map(label, ancestors))) == len(ancestors), "ambiguous package source"
    )
    result = []
    for key in ancestors:
        p, node = packages[key], graph[key]
        source = p["source"] or str(Path(p["manifest_path"]).relative_to(ROOT))
        outgoing = sorted(map(label, ancestors.intersection(node["dependencies"])))
        features = ",".join(sorted(node["features"]))
        result.append(f"{label(key)} {source} [{features}] -> {', '.join(outgoing)}")
    return sorted(result)


def check_paths(meta: dict, review: Review) -> None:
    lines = paths(meta, review)
    digest = hashlib.sha256("\n".join(lines).encode()).hexdigest()
    require(
        digest == review.path_digest,
        f"review the changed paths ({digest}):\n" + "\n".join(lines),
    )


def check_report(code: int, report: bytes, review: Review) -> None:
    """The baseline must actually report the expected maintenance condition."""
    require(code == 1, f"expected one pending maintenance notice, got status {code}")
    events = [json.loads(line) for line in report.splitlines()]
    *diagnostics, summary = events
    require(summary["type"] == "summary", "missing cargo-deny summary")
    require(
        {k: v["errors"] for k, v in summary["fields"].items()}
        == {
            "advisories": 1,
            "bans": 0,
            "licenses": 0,
            "sources": 0,
        },
        "additional or missing cargo-deny finding",
    )
    errors = []
    for event in diagnostics:
        require(event["type"] == "diagnostic", "unexpected cargo-deny event")
        fields = event["fields"]
        if fields["severity"] == "warning" and fields["code"] in {
            "duplicate",
            "license-not-encountered",
            "unmatched-source",
            "advisory-not-detected",
        }:
            continue
        require(
            fields["severity"] == "error" and fields["code"] == "unmaintained",
            "unexpected finding",
        )
        errors.append(fields)
    (notice,) = errors
    advisory = notice["advisory"]
    (graph,) = notice["graphs"]
    require(
        (advisory["id"], advisory["informational"], advisory["package"])
        == (review.advisory, "unmaintained", review.package)
        and advisory["withdrawn"] is None
        and advisory["cvss"] is None
        and graph["Krate"] == {"name": review.package, "version": review.version},
        "changed maintenance notice",
    )


def scoped(text: str, review: Review) -> str:
    source = tomllib.loads(text)
    marker = "\nignore = [\n"
    require(text.count(marker) == 1, "review deny.toml structure")
    item = f'    "{review.advisory}",\n'
    updated = text.replace(marker, marker + item)
    source["advisories"]["ignore"].insert(0, review.advisory)
    require(tomllib.loads(updated) == source, "unexpected policy change")
    return updated


def inspect(review: Review) -> dict:
    args = [
        "cargo",
        "metadata",
        "--format-version",
        "1",
        "--locked",
        "--manifest-path",
        review.manifest,
        *review.features,
    ]
    return json.loads(subprocess.check_output(args, cwd=ROOT, timeout=600))


def check_default(tree: str) -> None:
    names = {line.split()[0] for line in tree.splitlines() if line.strip()}
    require({"pid-sim", "pid-bridge"} <= names, "missing default consumers")
    require(
        names.isdisjoint({"pid-rerun", "chrono", "humantime", "rstar", "heapless"}),
        "optional package on default path",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("component", choices=REVIEWS)
    opts = parser.parse_args()
    review = REVIEWS[opts.component]
    require(
        subprocess.check_output(
            ["cargo-deny", "--version"], text=True, timeout=15
        ).strip()
        == "cargo-deny 0.20.2",
        "use cargo-deny 0.20.2",
    )
    if opts.component == "viewer":
        check_default(
            subprocess.check_output(
                [
                    "cargo",
                    "tree",
                    "--locked",
                    "--prefix",
                    "none",
                    "--target",
                    "all",
                    "--edges",
                    "normal,build",
                ],
                cwd=ROOT,
                text=True,
                timeout=600,
            )
        )
    check_paths(inspect(review), review)
    base = [
        "cargo-deny",
        "--log-level",
        "warn",
        "--manifest-path",
        review.manifest,
        "--locked",
        *review.features,
    ]
    original = POLICY.read_text(encoding="utf-8")
    scan = subprocess.run(
        [*base, "--config", str(POLICY), "--format", "json", "check", "--show-stats"],
        cwd=ROOT,
        capture_output=True,
        timeout=600,
        check=False,
    )
    try:
        require(not scan.stdout, "unexpected output from cargo-deny")
        check_report(scan.returncode, scan.stderr, review)
    except (KeyError, TypeError, ValueError):
        sys.stderr.buffer.write(scan.stdout + scan.stderr)
        raise
    print(
        f"Open maintenance notice: {review.advisory} {review.package} {review.version}, only for {opts.component} ({review.path_digest}).",
        flush=True,
    )
    with tempfile.TemporaryDirectory() as tmp:
        config = Path(tmp) / "deny.toml"
        config.write_text(scoped(original, review), encoding="utf-8")
        subprocess.run(
            [*base, "--config", str(config), "--offline", "check"],
            cwd=ROOT,
            timeout=600,
            check=True,
        )
    check_paths(inspect(review), review)
    require(
        POLICY.read_text(encoding="utf-8") == original, "policy changed during scan"
    )


if __name__ == "__main__":
    main()

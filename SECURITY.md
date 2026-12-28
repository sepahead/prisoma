# Security policy

## Supported source line

Prisoma 0.9.0 is a public GitHub source prerelease and research-software preview,
not a stable or production-supported release line. Security fixes are applied to
`main`; a later 0.9.x preview supersedes earlier previews. Older development
snapshots are unsupported, and no security-support or response-time SLA is
offered. Prisoma is research software, not a certified safety, security, medical,
or production-control system.

## Reporting a vulnerability

Use GitHub's private vulnerability-reporting form on the repository **Security**
tab. Do not open a public issue for a suspected vulnerability, credential,
private dataset, or exploit. Include, when available:

- the affected commit, platform, feature flags, and dependency lock;
- a minimal reproduction that contains no private data or live credentials;
- the expected and observed trust boundary;
- whether confidentiality, integrity, availability, provenance, or control-plane
  authority is affected; and
- any known workaround.

Do not test infrastructure or data unless you own it or have permission to assess it. There is no
bug-bounty program.

## Current trust boundaries

- The Agent Bridge binaries are loopback-only development tools. They do not
  authenticate users, authorize roles, provide TLS, or prevent a local proxy or
  tunnel from exposing the listener. Their path confinement is not a
  security-grade filesystem sandbox.
- The `--engram-host` TCP profile is read-only and finite. It conflicts with
  `--allow-mutations`. It exposes only describe, session, and status. It limits
  requests, line bytes, aggregate input, run-log bytes, run-log events, and
  pairing attempts. Run-log accounting includes the TCP prefix and terminal
  seal. The hosted unique-directory option uses atomic no-replace creation.
- That profile requires operator-paste pairing. One startup secret comes from
  the operating-system CSPRNG. Prisoma sends it once to stderr. Prisoma does not add it to a
  response or the run log. Mutual HMAC-SHA256 proofs
  bind the active profile, the request ID's RFC 8785 JCS form, and fresh 32-byte
  nonces. The first valid proof binds the secret to one TCP connection. Eight failed
  connections latch the bridge for that launch. Pairing proves startup-secret
  possession only. An operator can forward the secret, and another local
  process can read the terminal or squat the port before Prisoma listens.
  Pairing does not attest either process, and it does not prove that the
  reviewed source built the running executable. Engram must label process
  identity and transport authentication as false.
- Rerun conversion does not read attribution artifacts by default. The standalone
  converter requires `--load-attribution-artifacts`, then accepts only bounded
  relative regular, non-symlinked NumPy files below the run-log directory and
  verifies each file's recorded exact SHA-256 and canonical shape before output;
  bridge export never enables this capability. Converter input must be a non-symlink
  regular file, and headless output is a finalized, staged, file-synced, no-clobber
  `.rrd`. Viewer-specific event, input-byte, and projected-log-call limits constrain
  output amplification. The path checks reduce accidental traversal but are not a
  security-grade defense against hardlinks, aliases, or every concurrent mutation;
  digest verification still rejects changed artifact bytes.
- `crates/ncp-observer` is an optional, read-only, workspace-excluded consumer.
  Its checked fixtures and fault observatory are not live security validation,
  authenticated producer evidence, EC1 evidence, or permission to deploy an
  open NCP profile. The [observer lock](crates/ncp-observer/Cargo.lock) uses Zenoh 1.9.0
  with the [pinned transport backport](https://github.com/sepahead/zenoh-transport-lz4-backport/commit/9045545b72a77602a87f40203cb614b48157b4bc)
  and `lz4_flex` 0.11.6. CI also rejects `transport_compression`.
  This selection applies only to this consumer. It does not patch Zenoh in other applications.
  [The existing policy](deny.toml) lists `rustls-pemfile`, `paste` and `unsafe-libyaml` as maintenance exceptions.
  No such dependency is necessary for the separate [NCP 2 capture](crates/ncp-loop-capture/README.md).
- Run-log hashes and local ledgers provide integrity and reproducibility
  evidence within their stated threat model. They are not signatures, remote
  attestation, trusted timestamps, or proof of historical non-access.
- The SAFE adapter's strict formats reduce deserialization risk, but external
  datasets, model weights, checkpoints, and legacy conversions remain separate
  trust and rights boundaries. Pin and verify each artifact before use. Do not load an
  unverified downloaded checkpoint through a pickle-capable path. Prefer a reviewed
  weights-only or `safetensors` path. Use isolation for any required legacy conversion.

The canonical limitations are in [LIMITATIONS.md](LIMITATIONS.md) and the
implementation-specific threat boundaries are in `grandplan.md` sections 8 and
16. A passing test or dependency scan establishes only the behavior that test
or scan covers.

## Dependency maintenance

The following two maintenance notices remain open. They are not vulnerability exceptions.

| Component | Reviewed dependency | Removal condition |
| --- | --- | --- |
| Rerun 0.34.1 viewer, via Arrow 58.3.0 | [chrono 0.4.46](https://rustsec.org/advisories/RUSTSEC-2026-0543) | Replace or upgrade the viewer when the graph no longer requires chrono. |
| Optional NCP wire 1.0 observer, via `uhlc` 0.8.2 and `zenoh-util` 1.9.0 | [humantime 2.4.0](https://rustsec.org/advisories/RUSTSEC-2026-0542) | Remove the review when the observer no longer needs this library. |

The [maintenance gate](scripts/check_maintenance.py) binds the reverse dependency paths, sources, features and versions from locked Cargo metadata.
It checks that neither library is part of the default application build.
It first runs the unchanged policy. The only permitted error is the specified maintenance notice on its own graph.
It prints the notice and repeats all checks with one temporary, scoped policy change.
A different path, a different version, another error or a missing notice stops the check.
Review the graph again instead of copying a new digest.
The [other three checks](CONTRIBUTING.md#required-checks) do not use this exception.

The optional physics build uses a [private compatibility crate](crates/rstar-parry-compat/src/lib.rs).
Parry 0.29 asks for rstar 0.13, which requires heapless 0.8.
The bridge exposes only `Point` and `RTree` from the published rstar 0.14.0 with heapless 0.9.4.
It supports Parry’s three-dimensional `f64` index, not arbitrary implementations of the previous scalar trait.
The [test](crates/rstar-parry-compat/src/lib.rs) checks insertions and nearest neighbours against a linear scan.
Remove the bridge when Parry accepts the maintained index directly.

## Response and release handling

The maintainer will validate the report, determine affected revisions, and
coordinate a fix or documented scope reduction. A release is withdrawn or
superseded when its distributed artifact cannot be reconstructed, a critical
provenance claim is false, a security boundary is materially misstated, or a
known exploitable dependency remains in the distributed path. Public disclosure
is coordinated after users have a reasonable opportunity to update.

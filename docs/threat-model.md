# Threat model (short)

Scope: qtdb v0.3 local pipeline + static frontend. Simulated data only;
no production connectors, no network service, no credentials.

## Assets
- Integrity of findings, CBOM and benchmark artefacts (decisions are made from them).
- Privacy of identifiers in the estate (owner e-mails, hostnames) — synthetic
  here, real in Phase 2 connectors.
- Supply chain: pinned Python/JS dependencies.

## Threats & mitigations
| Threat | Mitigation in code |
|---|---|
| Tampered lake files / snapshot | SHA-256 manifest chaining every Parquet file (`qtdb/data/security.py`); verification fails on any byte change; evidence hashes on findings |
| Identifier leakage to disk/logs | Masking before persistence: SHA-256 pseudonyms for e-mails, zone-only hostnames; raw values never written |
| Malformed / poisoned input data | Pandera schema contract at the boundary (types, enums, ranges, strict columns); invalid frames raise, never flow downstream |
| Unsafe deserialisation / code exec | No `eval`, no `pickle`; JSON/YAML/Parquet only; Pydantic config with `extra="forbid"` and allowlists |
| Path escape via config | `output_dir` rejects `..`; compression allowlist |
| Vulnerable dependencies | Exact pins in `requirements.txt`; `pip-audit` in the release checklist (see build report) |
| Over-claiming | SIMULATED badge in UI + snapshot; assumptions declared in YAML; benchmark labelled measured/single-node |

## Out of scope (honest limits)
- No authentication/authorisation (static demo, no server).
- Manifest hash is integrity, not a signature: an attacker who can rewrite
  both files and manifest can forge it. Phase 2: sign with a managed key.
- Pseudonyms are deterministic (linkable by design for joins); they are not
  anonymisation against an attacker holding the original identifier list.
- Single-node batch; no streaming, no distributed execution claims.

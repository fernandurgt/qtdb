"""Motor de regras declarativas de hardening com evidência auditável.

Cada regra aponta uma categoria do CIS Benchmark (confirmar a numeração exata na versão
do benchmark do SGBD usado) e o mapeamento indicativo para NIS2, DORA, GDPR e ISO/IEC 27001.
O mapeamento é um apoio técnico, não parecer jurídico: validar com compliance.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from string import Template
from typing import Callable

import pandas as pd

RULE_VERSION = "2026.1"
SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}


@dataclass(frozen=True)
class Rule:
    rule_id: str
    title: str
    severity: str
    cis_ref: str
    controls: dict[str, tuple[str, ...]]
    effort_days: float
    check: Callable[[pd.Series], bool]
    observed: Callable[[pd.Series], str]


RULES: tuple[Rule, ...] = (
    Rule(
        rule_id="QTDB-TLS-001",
        title="Legacy TLS enabled (below 1.2)",
        severity="high",
        cis_ref="CIS Benchmark: Encryption in transit (minimum TLS 1.2)",
        controls={"NIS2": ("Art.21(2)(h)",), "DORA": ("Art.9(4)(d)",),
                  "GDPR": ("Art.32(1)(a)",), "ISO27001": ("A.8.24", "A.8.20")},
        effort_days=1.0,
        check=lambda r: r["tls_version"] in ("TLSv1.0", "TLSv1.1"),
        observed=lambda r: f"tls_version={r['tls_version']}",
    ),
    Rule(
        rule_id="QTDB-ENC-002",
        title="Encryption at rest (TDE) disabled",
        severity="high",
        cis_ref="CIS Benchmark: Encryption at rest / TDE",
        controls={"NIS2": ("Art.21(2)(h)",), "DORA": ("Art.9(4)(d)",),
                  "GDPR": ("Art.32(1)(a)",), "ISO27001": ("A.8.24",)},
        effort_days=3.0,
        check=lambda r: not bool(r["tde_enabled"]),
        observed=lambda r: f"tde_enabled={bool(r['tde_enabled'])}",
    ),
    Rule(
        rule_id="QTDB-NET-003",
        title="Public network exposure (0.0.0.0/0)",
        severity="critical",
        cis_ref="CIS Benchmark: Network access / listener binding",
        controls={"NIS2": ("Art.21(2)(g)",), "DORA": ("Art.9(4)(c)",),
                  "GDPR": ("Art.32(1)(b)",), "ISO27001": ("A.8.20", "A.8.21")},
        effort_days=0.5,
        check=lambda r: bool(r["public_exposure"]),
        observed=lambda r: f"public_exposure={bool(r['public_exposure'])}",
    ),
    Rule(
        rule_id="QTDB-AUTH-004",
        title="Weak password hashes (MD5/SHA-1/SCRAM-SHA-1)",
        severity="medium",
        cis_ref="CIS Benchmark: Authentication / password hashing",
        controls={"NIS2": ("Art.21(2)(i)",), "DORA": ("Art.9(4)(d)",),
                  "GDPR": ("Art.32(1)(b)",), "ISO27001": ("A.8.5",)},
        effort_days=1.5,
        check=lambda r: bool(r["weak_password_hashes"]),
        observed=lambda r: f"weak_password_hashes={bool(r['weak_password_hashes'])}",
    ),
    Rule(
        rule_id="QTDB-PRIV-005",
        title="Excessive privileges (SUPERUSER/DBA/sysadmin)",
        severity="high",
        cis_ref="CIS Benchmark: Authorization / least privilege",
        controls={"NIS2": ("Art.21(2)(i)",), "DORA": ("Art.9(4)(c)",),
                  "GDPR": ("Art.32(1)(b)",), "ISO27001": ("A.8.2", "A.8.3")},
        effort_days=1.0,
        check=lambda r: bool(r["excessive_privileges"]),
        observed=lambda r: f"excessive_privileges={bool(r['excessive_privileges'])}",
    ),
)

_FALLBACK = "-- Consult the $engine CIS Benchmark for this control ($db_name)."

REMEDIATION: dict[str, dict[str, str]] = {
    "QTDB-TLS-001": {
        "PostgreSQL": "ALTER SYSTEM SET ssl = 'on';\nALTER SYSTEM SET ssl_min_protocol_version = 'TLSv1.2';\nSELECT pg_reload_conf();",
        "Oracle": "-- sqlnet.ora ($db_name), server and client\nSSL_VERSION = 1.2\nSQLNET.ENCRYPTION_SERVER = REQUIRED\n-- Apply: lsnrctl reload",
        "SQL Server": "-- SQL Server Configuration Manager > Protocols > Force Encryption = Yes\n-- Disable TLS 1.0/1.1 via SCHANNEL (Windows registry) and restart the service.\nSELECT session_id, encrypt_option FROM sys.dm_exec_connections; -- validate",
        "MongoDB": "# mongod.conf ($db_name)\nnet:\n  tls:\n    mode: requireTLS\n    disabledProtocols: TLS1_0,TLS1_1",
        "Redis": "# redis.conf\ntls-protocols \"TLSv1.2 TLSv1.3\"\ntls-port 6379\nport 0",
        "Snowflake": "-- Managed service: validate the minimum TLS version in the account configuration.",
    },
    "QTDB-ENC-002": {
        "Oracle": "ADMINISTER KEY MANAGEMENT SET KEY IDENTIFIED BY \"<wallet_password>\" WITH BACKUP;\nALTER TABLESPACE <tablespace> ENCRYPTION ONLINE USING 'AES256' ENCRYPT;",
        "SQL Server": "USE [$db_name];\nCREATE DATABASE ENCRYPTION KEY WITH ALGORITHM = AES_256 ENCRYPTION BY SERVER CERTIFICATE <TdeCert>;\nALTER DATABASE [$db_name] SET ENCRYPTION ON;",
        "PostgreSQL": "-- PostgreSQL has no native TDE.\n-- Options: volume encryption (LUKS/EBS+KMS) or a distribution with TDE.\nSHOW data_directory; -- identify the volume to encrypt",
        "MongoDB": "# mongod.conf (Enterprise)\nsecurity:\n  enableEncryption: true\n  kmipServerName: <host_kms>",
        "Redis": "-- Redis has no native encryption at rest: encrypt the volume and use TLS in transit.",
        "Snowflake": "-- Encryption at rest (AES-256) is managed by the provider.",
    },
    "QTDB-NET-003": {
        "PostgreSQL": "-- pg_hba.conf: remove 0.0.0.0/0 rules and restrict to the application subnet\nhostssl all all 10.0.0.0/24 scram-sha-256\nALTER SYSTEM SET listen_addresses = '<internal_ip>';",
        "Oracle": "-- sqlnet.ora\nTCP.VALIDNODE_CHECKING = YES\nTCP.INVITED_NODES = (<app_ip1>, <app_ip2>)",
        "SQL Server": "-- Restrict via firewall/NSG to the application subnet and remove public access.\nSELECT local_net_address, client_net_address FROM sys.dm_exec_connections; -- validate sources",
        "MongoDB": "# mongod.conf\nnet:\n  bindIp: 127.0.0.1,<internal_ip>",
        "Redis": "# redis.conf\nbind <internal_ip>\nprotected-mode yes\nrequirepass <strong_password>",
        "Snowflake": "CREATE NETWORK POLICY restrict_corp ALLOWED_IP_LIST = ('<corporate_cidr>');\nALTER ACCOUNT SET NETWORK_POLICY = restrict_corp;",
    },
    "QTDB-AUTH-004": {
        "PostgreSQL": "ALTER SYSTEM SET password_encryption = 'scram-sha-256';\nSELECT pg_reload_conf();\n-- Reset legacy passwords (md5): ALTER ROLE <role> PASSWORD '<new_password>';",
        "Oracle": "-- sqlnet.ora\nSQLNET.ALLOWED_LOGON_VERSION_SERVER = 12a\n-- Force a new password: ALTER USER <user> PASSWORD EXPIRE;",
        "SQL Server": "-- Prefer Windows/Entra ID authentication; for SQL logins:\nALTER LOGIN [<login>] WITH CHECK_POLICY = ON, CHECK_EXPIRATION = ON;",
        "MongoDB": "db.adminCommand({ setParameter: 1, authenticationMechanisms: [\"SCRAM-SHA-256\"] });\n// Recreate legacy users with the SCRAM-SHA-256 mechanism.",
    },
    "QTDB-PRIV-005": {
        "PostgreSQL": "SELECT rolname FROM pg_roles WHERE rolsuper AND rolname <> 'postgres';\nALTER ROLE <app_role> NOSUPERUSER NOCREATEDB NOCREATEROLE;\nREVOKE ALL ON SCHEMA public FROM PUBLIC;",
        "Oracle": "SELECT grantee FROM dba_role_privs WHERE granted_role = 'DBA';\nREVOKE DBA FROM <user>;\nGRANT CREATE SESSION TO <user>;",
        "SQL Server": "SELECT m.name FROM sys.server_role_members r\nJOIN sys.server_principals m ON r.member_principal_id = m.principal_id\nWHERE r.role_principal_id = SUSER_ID('sysadmin');\nALTER SERVER ROLE sysadmin DROP MEMBER [<login>];",
        "MongoDB": "db.getSiblingDB('admin').revokeRolesFromUser('<user>', [{ role: 'root', db: 'admin' }]);",
        "Snowflake": "SHOW GRANTS OF ROLE ACCOUNTADMIN;\nREVOKE ROLE ACCOUNTADMIN FROM USER <user>;",
        "Redis": "ACL SETUSER <user> on >password ~app:* +@read +@write -@dangerous",
    },
}


def remediation_sql(rule_id: str, engine: str, db_name: str) -> str:
    """Script de correção para a regra no SGBD informado (modelo a ser adaptado)."""
    template = REMEDIATION.get(rule_id, {}).get(engine, _FALLBACK)
    return Template(template).safe_substitute(engine=engine, db_name=db_name)


def _evidence_hash(payload: dict) -> str:
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


FINDING_COLUMNS = [
    "finding_id", "db_id", "db_name", "engine", "rule_id", "title", "severity", "cis_ref",
    "controls", "observed_value", "timestamp_utc", "evidence_sha256",
    "remediation_sql", "effort_days",
]


def evaluate(inventory: pd.DataFrame, rules: tuple[Rule, ...] = RULES,
             timestamp: str | None = None) -> pd.DataFrame:
    """Avalia cada base contra as regras e devolve achados com evidência SHA-256."""
    ts = timestamp or datetime.now(timezone.utc).isoformat(timespec="seconds")
    rows: list[dict] = []
    for _, db in inventory.iterrows():
        for rule in rules:
            if not rule.check(db):
                continue
            observed = rule.observed(db)
            evidence = _evidence_hash({
                "rule_id": rule.rule_id, "rule_version": RULE_VERSION,
                "db_id": db["db_id"], "observed": observed, "timestamp_utc": ts,
            })
            rows.append({
                "finding_id": f"{db['db_id']}-{rule.rule_id}",
                "db_id": db["db_id"], "db_name": db["db_name"], "engine": db["engine"],
                "rule_id": rule.rule_id, "title": rule.title, "severity": rule.severity,
                "cis_ref": rule.cis_ref, "controls": rule.controls,
                "observed_value": observed, "timestamp_utc": ts, "evidence_sha256": evidence,
                "remediation_sql": remediation_sql(rule.rule_id, db["engine"], db["db_name"]),
                "effort_days": rule.effort_days,
            })
    out = pd.DataFrame(rows, columns=FINDING_COLUMNS)
    if out.empty:
        return out
    rank = out["severity"].map(SEVERITY_ORDER)
    return out.assign(_r=rank).sort_values(["_r", "db_id"]).drop(columns="_r").reset_index(drop=True)

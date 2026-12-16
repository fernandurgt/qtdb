import { useEffect, useMemo, useState } from 'react';

const SEV = {
  critical: { label: 'Critical', color: '#f43f5e' },
  high: { label: 'High', color: '#fb923c' },
  medium: { label: 'Medium', color: '#facc15' },
  low: { label: 'Low', color: '#38bdf8' },
};
const SCENARIO_LABEL = {
  optimistic: 'Optimistic',
  base: 'Base',
  conservative: 'Conservative',
};

const eur = (v) =>
  Math.abs(v) >= 1e6
    ? `€${(v / 1e6).toLocaleString('en-GB', { maximumFractionDigits: 2 })}M`
    : `€${Math.round(v / 1e3).toLocaleString('en-GB')}k`;
const pct = (v) => `${(v ?? 0).toFixed(0)}%`;

// Single UI contract for profile payloads, whether they come from the
// static snapshot or the Java API (which serves the same artefact node).
// Older cached artefacts may lack newer fields (e.g. coverage
// denominators); normalise with defaults instead of crashing to a
// black screen, and reject payloads that do not match the contract.
const FRAMEWORKS = ['NIS2', 'DORA', 'GDPR', 'ISO27001'];
const DEFAULT_VERIFIABLE = { NIS2: 3, DORA: 2, GDPR: 2, ISO27001: 6 };

export function normalizeProfile(profile) {
  if (!profile || typeof profile !== 'object') return profile;
  const coverage = profile.coverage || {};
  return {
    ...profile,
    coverage: {
      organisation_pct: Object.fromEntries(
        FRAMEWORKS.map((fw) => [fw, coverage.organisation_pct?.[fw] ?? 0])),
      per_database: (coverage.per_database || []).map((row) => ({
        ...row,
        ...Object.fromEntries(FRAMEWORKS.map((fw) => [fw, row[fw] ?? 0])),
      })),
      verifiable_controls: { ...DEFAULT_VERIFIABLE, ...(coverage.verifiable_controls || {}) },
      note: coverage.note || 'Coverage counts only the controls qtdb rules can verify; it is not formal compliance.',
      dora_applicability: coverage.dora_applicability || '',
    },
  };
}

export function isValidProfile(p, slug) {
  return Boolean(p && p.slug === slug && p.risk?.total_now && p.mosca
    && Array.isArray(p.investment_ranking) && p.coverage?.organisation_pct);
}

function Histogram({ risk }) {
  const { edges_eur: edges, counts_now: now, counts_remediated: rem } = risk.histogram;
  const W = 720, H = 260, PAD = 34;
  const maxCount = Math.max(...now, ...rem, 1);
  const maxEdge = edges[edges.length - 1];
  const x = (v) => PAD + (v / maxEdge) * (W - PAD * 2);
  const bw = (W - PAD * 2) / now.length;
  const markers = [
    ['P10', risk.total_now.p10], ['P50', risk.total_now.p50], ['P90', risk.total_now.p90],
  ];
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="chart" role="img"
      aria-label="Monte Carlo distribution of annualised loss expectancy, current vs remediated">
      {now.map((c, i) => (
        <rect key={`n${i}`} x={PAD + i * bw} width={Math.max(bw - 1, 1)}
          y={H - PAD - (c / maxCount) * (H - PAD * 2)}
          height={(c / maxCount) * (H - PAD * 2)} fill="#f43f5e" opacity="0.72" rx="1" />
      ))}
      {rem.map((c, i) => (
        <rect key={`r${i}`} x={PAD + i * bw} width={Math.max(bw - 1, 1)}
          y={H - PAD - (c / maxCount) * (H - PAD * 2)}
          height={(c / maxCount) * (H - PAD * 2)} fill="#2dd4bf" opacity="0.75" rx="1" />
      ))}
      {markers.map(([label, v]) => (
        <g key={label}>
          <line x1={x(v)} x2={x(v)} y1={PAD - 8} y2={H - PAD}
            stroke="#e2e8f0" strokeDasharray="3 4" opacity="0.8" />
          <text x={x(v)} y={PAD - 14} className="chart-label" textAnchor="middle">
            {label} {eur(v)}
          </text>
        </g>
      ))}
      <text x={PAD} y={H - 8} className="chart-axis">€0</text>
      <text x={W - PAD} y={H - 8} className="chart-axis" textAnchor="end">
        {eur(maxEdge)} / year
      </text>
    </svg>
  );
}

function MoscaChart({ mosca }) {
  const assets = [...mosca.assets].sort((a, b) => a.total_xy - b.total_xy);
  const scenarios = Object.entries(mosca.scenarios_years);
  const maxYears = Math.max(...assets.map((a) => a.total_xy), ...scenarios.map(([, z]) => z)) * 1.08;
  const W = 720, rowH = 34, PAD = 210, H = assets.length * rowH + 46;
  const x = (v) => PAD + (v / maxYears) * (W - PAD - 16);
  const zColors = ['#2dd4bf', '#facc15', '#f43f5e'];
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="chart" role="img"
      aria-label="Mosca theorem: secrecy lifetime plus migration time versus quantum horizon scenarios">
      {assets.map((a, i) => {
        const y = 18 + i * rowH;
        return (
          <g key={a.db_id}>
            <text x={PAD - 10} y={y + 15} className="chart-name" textAnchor="end">{a.db_name}</text>
            <rect x={x(0)} y={y} height="18" width={x(a.retention_years_x) - x(0)}
              fill="#818cf8" rx="3" />
            <rect x={x(a.retention_years_x)} y={y} height="18"
              width={Math.max(x(a.total_xy) - x(a.retention_years_x), 2)}
              fill="#f43f5e" opacity="0.85" rx="3" />
            <text x={x(a.total_xy) + 6} y={y + 14} className="chart-axis">
              X+Y = {a.total_xy}y
            </text>
          </g>
        );
      })}
      {scenarios.map(([name, z], i) => (
        <g key={name}>
          <line x1={x(z)} x2={x(z)} y1="8" y2={H - 26}
            stroke={zColors[i % 3]} strokeDasharray="5 4" strokeWidth="1.6" />
          <text x={x(z)} y={H - 8} fill={zColors[i % 3]} className="chart-z" textAnchor="middle">
            Z {SCENARIO_LABEL[name] || name} = {z}y
          </text>
        </g>
      ))}
    </svg>
  );
}

function Bar({ value, max, color }) {
  return (
    <div className="bar-track">
      <div className="bar-fill" style={{ width: `${max ? (value / max) * 100 : 0}%`, background: color }} />
    </div>
  );
}

function Kpi({ label, value, sub, accent }) {
  return (
    <div className="kpi" style={{ '--accent': accent }}>
      <span className="kpi-label">{label}</span>
      <strong className="kpi-value">{value}</strong>
      <span className="kpi-sub">{sub}</span>
    </div>
  );
}

function Executive({ profile }) {
  const { risk, mosca, investment_ranking: ranking, coverage } = profile;
  const reduction = risk.total_now.p50 - risk.total_remediated.p50;
  const reductionPct = risk.total_now.p50 ? (reduction / risk.total_now.p50) * 100 : 0;
  const maxRank = Math.max(...ranking.map((r) => r.reduction_per_day), 1);
  return (
    <>
      <section className="kpis">
        <Kpi label="Annual loss expectancy · P10" value={eur(risk.total_now.p10)}
          sub="10th percentile, FAIR Monte Carlo" accent="#38bdf8" />
        <Kpi label="Annual loss expectancy · P50" value={eur(risk.total_now.p50)}
          sub="Median of simulated annual loss (all databases)" accent="#facc15" />
        <Kpi label="Annual loss expectancy · P90" value={eur(risk.total_now.p90)}
          sub="Stress case, 90th percentile" accent="#f43f5e" />
        <Kpi label="P50 after remediation" value={eur(risk.total_remediated.p50)}
          sub={`−${eur(reduction)} / year (−${reductionPct.toFixed(0)}%) if findings are fixed`}
          accent="#2dd4bf" />
      </section>

      <section className="grid-2">
        <article className="panel">
          <header>
            <h2>Loss distribution</h2>
            <p>{risk.iterations.toLocaleString('en-GB')} Monte Carlo iterations (seed {risk.seed}) ·
              <span className="dot" style={{ background: '#f43f5e' }} /> today
              <span className="dot" style={{ background: '#2dd4bf' }} /> remediated</p>
          </header>
          <Histogram risk={risk} />
          <p className="rank-sub">Axis truncated at P99.5 for readability;{' '}
            {risk.histogram.overflow_now} of {risk.iterations.toLocaleString('en-GB')}{' '}
            iterations sit above the axis (the worst tail is counted, not dropped).</p>
        </article>

        <article className="panel">
          <header>
            <h2>Where the money goes first</h2>
            <p>Investment ranking: P50 risk reduction per indicative remediation day.
              Per-database medians do not add up to the portfolio median
              (median of a sum ≠ sum of medians).</p>
          </header>
          <ol className="ranking">
            {ranking.map((r, i) => (
              <li key={r.db_id}>
                <span className="rank-n">{i + 1}</span>
                <div className="rank-body">
                  <div className="rank-head">
                    <strong>{r.db_name}</strong>
                    <span>{r.has_hardening_findings
                      ? `${eur(r.reduction_p50)}/yr · ${r.effort_days_total}d indicative effort`
                      : 'no hardening finding'}</span>
                  </div>
                  <Bar value={r.reduction_per_day} max={maxRank} color="#2dd4bf" />
                  <span className="rank-sub">{r.has_hardening_findings
                    ? `${eur(r.reduction_per_day)} of risk retired per day`
                    : `Residual ALE P50 ${eur(r.residual_ale_p50)}/yr remains; ` +
                      (r.pq_status === 'post_quantum'
                        ? 'already post-quantum.'
                        : 'classical key — PQC migration still required' +
                          (r.mosca_at_risk_conservative ? ' (at risk, conservative Z).' : '.'))}</span>
                </div>
              </li>
            ))}
          </ol>
        </article>
      </section>

      <section className="panel">
        <header>
          <h2>Post-quantum exposure — Mosca&rsquo;s theorem (X + Y &gt; Z)</h2>
          <p>
            <span className="dot" style={{ background: '#818cf8' }} /> X secrecy lifetime
            <span className="dot" style={{ background: '#f43f5e' }} /> Y migration time.
            Assets whose bar crosses a Z line are already late for that scenario.
          </p>
        </header>
        <div className="scenario-cards">
          {Object.entries(mosca.at_risk).map(([name, n]) => (
            <div className="scenario" key={name}>
              <strong>{n} of {profile.databases}</strong>
              <span>at risk · {SCENARIO_LABEL[name] || name} Z = {mosca.scenarios_years[name]}y</span>
            </div>
          ))}
        </div>
        <MoscaChart mosca={mosca} />
      </section>

      <section className="panel">
        <header>
          <h2>Control coverage by framework</h2>
            <p>{coverage.note} Percentages are means across databases over a
              small set of verifiable controls — denominators shown.
              {' '}{coverage.dora_applicability}</p>
        </header>
        <div className="coverage">
          {Object.entries(coverage.organisation_pct).map(([fw, v]) => (
            <div className="coverage-row" key={fw}>
              <span className="coverage-name">{fw === 'ISO27001' ? 'ISO 27001' : fw}</span>
              <Bar value={v} max={100} color={v >= 60 ? '#2dd4bf' : v >= 40 ? '#facc15' : '#f43f5e'} />
              <strong>{pct(v)} <span className="dim">of {coverage.verifiable_controls[fw]} verifiable</span></strong>
            </div>
          ))}
        </div>
      </section>
    </>
  );
}

function Technical({ profile }) {
  const [severity, setSeverity] = useState('all');
  const findings = useMemo(
    () => profile.findings.filter((f) => severity === 'all' || f.severity === severity),
    [profile, severity],
  );
  const downloadCbom = () => {
    const blob = new Blob([JSON.stringify(profile.cbom, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'qtdb_cbom.cdx.json';
    a.click();
    URL.revokeObjectURL(url);
  };
  return (
    <>
      <section className="kpis">
        {Object.entries(SEV).map(([key, meta]) => (
          <Kpi key={key} label={`${meta.label} findings`}
            value={profile.severity_counts[key]}
            sub="evidence-hashed, rule-versioned" accent={meta.color} />
        ))}
      </section>

      <section className="panel">
        <header className="panel-head-row">
          <div>
            <h2>Findings with auditable evidence</h2>
            <p>Declarative hardening rules mapped to NIS2, DORA, GDPR and ISO 27001 controls. Evidence hash covers the declared observed value, rule version and timestamp — it does not prove the live state of a real database.</p>
          </div>
          <div className="filters" role="group" aria-label="Filter by severity">
            {['all', ...Object.keys(SEV)].map((s) => (
              <button key={s} className={severity === s ? 'chip active' : 'chip'}
                aria-pressed={severity === s}
                onClick={() => setSeverity(s)}>
                {s === 'all' ? 'All' : SEV[s].label}
              </button>
            ))}
          </div>
        </header>
        <div className="table-wrap">
          <table>
            <thead>
              <tr><th>Severity</th><th>Database</th><th>Finding</th><th>Observed</th>
                <th>Controls</th><th>Effort</th><th>Evidence</th></tr>
            </thead>
            <tbody>
              {findings.map((f) => (
                <tr key={f.finding_id}>
                  <td><span className="sev" style={{ '--sev': SEV[f.severity].color }}>{f.severity}</span></td>
                  <td><strong>{f.db_name}</strong><span className="cell-sub">{f.engine} · {f.rule_id}</span></td>
                  <td>{f.title}<span className="cell-sub">{f.cis_ref}</span></td>
                  <td><code>{f.observed_value}</code></td>
                  <td className="controls">
                    {Object.entries(f.controls).map(([fw, cs]) => (
                      <span key={fw}>{fw}: {cs.join(', ')}</span>
                    ))}
                  </td>
                  <td>{f.effort_days}d <span className="dim">indicative</span></td>
                  <td><code title={f.evidence_sha256}>{f.evidence_sha256.slice(0, 12)}…</code></td>
                </tr>
              ))}
              {findings.length === 0 && (
                <tr><td colSpan="7" className="empty">No findings at this severity.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      <section className="panel">
        <header className="panel-head-row">
          <div>
            <h2>Cryptographic inventory</h2>
            <p>Exportable as a CycloneDX 1.6 CBOM for audit and migration planning</p>
          </div>
          <button className="primary" onClick={downloadCbom}>Download CBOM (JSON)</button>
        </header>
        <div className="table-wrap">
          <table>
            <thead>
              <tr><th>Database</th><th>Engine</th><th>TLS</th><th>Cipher suite</th>
                <th>Key algorithm</th><th>PQ status</th><th>X + Y</th><th>Criticality</th></tr>
            </thead>
            <tbody>
              {profile.inventory.map((db) => {
                const mosca = profile.mosca.assets.find((a) => a.db_id === db.db_id);
                return (
                  <tr key={db.db_id}>
                    <td><strong>{db.db_name}</strong><span className="cell-sub">{db.db_id}</span></td>
                    <td>{db.engine}</td>
                    <td><code>{db.tls_version}</code></td>
                    <td><code className="cipher">{db.cipher_suite}</code></td>
                    <td>{db.key_algorithm}-{db.key_size}</td>
                    <td>
                      <span className={db.pq_status === 'post_quantum' ? 'pq ok' : 'pq bad'}>
                        {db.pq_status === 'post_quantum' ? 'post-quantum' : 'classical · vulnerable'}
                      </span>
                    </td>
                    <td>{mosca ? `${mosca.total_xy}y` : '—'}</td>
                    <td><span role="img" aria-label={`Criticality ${db.criticality} of 5`}>
                      {'●'.repeat(db.criticality)}<span className="dim">{'●'.repeat(5 - db.criticality)}</span>
                      {' '}{db.criticality}/5</span></td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      <section className="panel">
        <header>
          <h2>Coverage per database</h2>
          <p>{profile.coverage.note} {profile.coverage.dora_applicability}</p>
        </header>
        <div className="table-wrap">
          <table>
            <thead>
              <tr><th>Database</th><th>NIS2</th><th>DORA</th><th>GDPR</th><th>ISO 27001</th></tr>
            </thead>
            <tbody>
              {profile.coverage.per_database.map((row) => (
                <tr key={row.db_id}>
                  <td><strong>{row.db_name}</strong></td>
                  {['NIS2', 'DORA', 'GDPR', 'ISO27001'].map((fw) => (
                    <td key={fw}>
                      <span className="cov-cell">
                        <Bar value={row[fw]} max={100}
                          color={row[fw] >= 60 ? '#2dd4bf' : row[fw] >= 40 ? '#facc15' : '#f43f5e'} />
                        {pct(row[fw])} ({Math.round(row[fw] / 100 * profile.coverage.verifiable_controls[fw])}/{profile.coverage.verifiable_controls[fw]})
                      </span>
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}

function DataEngineering({ bench }) {
  if (!bench) {
    return (
      <section className="panel">
        <header><h2>Data engineering at scale</h2>
          <p>Run <code>python scripts/benchmark_data.py</code> and regenerate the snapshot.</p>
        </header>
      </section>
    );
  }
  const agg = bench.aggregates;
  const maxStage = Math.max(...bench.stages.map((s) => s.rows_per_second), 1);
  const num = (v) => v.toLocaleString('en-GB');
  return (
    <>
      <section className="kpis">
        <Kpi label="Synthetic events processed" value={num(bench.rows)}
          sub={`${bench.columns} columns · seed ${bench.seed} · SIMULATED`} accent="#38bdf8" />
        <Kpi label="End-to-end throughput" value={`${num(bench.total_rows_per_second)}/s`}
          sub={`generate → validate → mask → persist → manifest → query → verify in ${bench.total_seconds}s (sum of timed stages)`}
          accent="#2dd4bf" />
        <Kpi label="Parquet lake size" value={`${(bench.parquet_bytes / 1e6).toFixed(1)} MB`}
          sub={`${bench.bytes_per_row} B/row · ${bench.partitions} partitions · ${bench.compression}`}
          accent="#facc15" />
        <Kpi label="Integrity manifest" value={bench.integrity.verified ? 'SHA-256 ✓' : 'FAILED'}
          sub={`chain ${bench.integrity.manifest_sha256.slice(0, 12)}… · tamper-evident`}
          accent="#818cf8" />
      </section>

      <p className="rank-sub">Global benchmark across all profiles — the profile
        selector does not filter this view.</p>
      <section className="grid-2">
        <article className="panel">
          <header>
            <h2>Pipeline stages — measured, not estimated</h2>
            <p>Polars {bench.stack.polars} · PyArrow {bench.stack.pyarrow} ·
              DuckDB {bench.stack.duckdb} · Python {bench.stack.python}. {bench.note}</p>
          </header>
          <ol className="ranking">
            {bench.stages.map((s) => (
              <li key={s.stage}>
                <div className="rank-body">
                  <div className="rank-head">
                    <strong>{s.stage}</strong>
                    <span>{s.seconds}s · {num(s.rows_per_second)} rows/s</span>
                  </div>
                  <Bar value={s.rows_per_second} max={maxStage} color="#38bdf8" />
                </div>
              </li>
            ))}
          </ol>
        </article>

        <article className="panel">
          <header>
            <h2>What DuckDB found in the lake</h2>
            <p>Analytical SQL over Hive-partitioned Parquet (profile/severity),
              partition pruning, no Python-side loading.</p>
          </header>
          <div className="coverage">
            {agg.by_severity.map((r) => (
              <div className="coverage-row" key={r.severity}>
                <span className="coverage-name" style={{ color: SEV[r.severity].color }}>
                  {SEV[r.severity].label}</span>
                <Bar value={r.events} max={bench.rows} color={SEV[r.severity].color} />
                <strong>{num(r.events)}</strong>
              </div>
            ))}
          </div>
          <p className="rank-sub" style={{ marginTop: 14 }}>
            Mosca at risk (classical keys only, X+Y &gt; 15y; PQC assets excluded): <strong>{num(agg.mosca_at_risk_base_z15)}</strong> ·
            post-quantum events: <strong>{num(agg.pqc_events)}</strong> ·
            legacy TLS: <strong>{num(agg.legacy_tls_events)}</strong> of {num(agg.total_events)}.
          </p>
        </article>
      </section>

      <section className="panel">
        <header>
          <h2>Security by construction</h2>
          <p>Schema contract (Pandera) at the boundary · identifiers masked with
            SHA-256 pseudonyms before anything touches disk · strict Pydantic config,
            no eval/pickle · pinned dependencies · every file hashed into a
            tamper-evident manifest. Data is simulated; the engineering is real.</p>
        </header>
      </section>
    </>
  );
}

function MlStats({ profile, ml }) {
  const fit = profile.loss_distribution_fit;
  const an = ml?.anomaly_detection;
  if (!fit || !an) return <section className="panel"><p>ML stats unavailable in this snapshot.</p></section>;
  return (
    <>
      <section className="kpis">
        <Kpi label="Loss distribution (SciPy)" value={`Lognormal σ=${fit.shape_sigma.toFixed(3)}`}
          sub={`KS=${fit.ks_statistic.toFixed(4)} · p=${fit.ks_pvalue.toFixed(4)} (descriptive) · ${fit.samples.toLocaleString('en-GB')} samples`} />
        <Kpi label="Median ALE · parametric" value={eur(fit.quantiles.p50.parametric_eur)}
          sub={`95% CI ${eur(fit.median_ci95_eur[0])}–${eur(fit.median_ci95_eur[1])}`} />
        <Kpi label="P99 tail · parametric" value={eur(fit.quantiles.p99.parametric_eur)}
          sub={`empirical ${eur(fit.quantiles.p99.empirical_eur)}`} accent />
        <Kpi label="Review queue · top 1% by score (sklearn)" value={`${an.flagged.toLocaleString('en-GB')} / ${an.events_scored.toLocaleString('en-GB')}`}
          sub={`IsolationForest · contamination ${an.contamination} sets queue size · seed ${an.seed} · global, all profiles`} />
      </section>
      <section className="panel">
        <p className="rank-sub"><strong>Goodness of fit:</strong> {fit.ks_verdict}.
          {' '}KS method: {fit.ks_method}. The lognormal fit is not sold as validated.</p>
        <h2>Top anomalous simulated assets — review queue (global, all profiles)</h2>
        <p className="muted">{an.note} Features: {an.features.join(', ')}.</p>
        <div className="table-wrap"><table>
          <thead><tr><th>Asset</th><th>Profile</th><th>Severity</th><th>Rule</th><th>Key</th><th>TLS</th><th>Crit.</th><th>Records</th><th>Score</th></tr></thead>
          <tbody>
            {an.top_anomalies.map((t) => (
              <tr key={t.event_id}>
                <td>{t.db_id}</td><td>{t.profile}</td>
                <td style={{ color: SEV[t.severity]?.color }}>{t.severity}</td>
                <td>{t.rule_id}</td><td>{t.key_algorithm}</td><td>{t.tls_version}</td>
                <td>{t.criticality}</td><td>{t.records_exposed.toLocaleString('en-GB')}</td>
                <td>{t.anomaly_score.toFixed(3)}</td>
              </tr>
            ))}
          </tbody>
        </table></div>
        <p className="muted">{fit.note}</p>
      </section>
    </>
  );
}

export default function App() {
  const [snapshot, setSnapshot] = useState(null);
  const [error, setError] = useState(null);
  const [profileIdx, setProfileIdx] = useState(0);
  const [view, setView] = useState('executive');
  const [apiProfile, setApiProfile] = useState(null);
  const [dataSource, setDataSource] = useState('snapshot');

  useEffect(() => {
    fetch(`${import.meta.env.BASE_URL}snapshot.json`, { cache: 'no-cache' })
      .then((r) => { if (!r.ok) throw new Error(`snapshot.json: HTTP ${r.status}`); return r.json(); })
      .then((d) => setSnapshot({ ...d, profiles: d.profiles.map(normalizeProfile) }))
      .catch((e) => setError(e.message));
  }, []);

  if (error) {
    return (
      <main className="shell">
        <div className="panel error">
          <h1>Snapshot unavailable</h1>
          <p>{error}. Generate it with <code>python scripts/generate_snapshot.py</code> and rebuild.</p>
        </div>
      </main>
    );
  }
  // A6: when the Java API is reachable (local/Docker stack), the profile
  // is served by Spring Boot; otherwise the static snapshot is the
  // fallback, so the GitHub Pages demo keeps working with no backend.
  const slug = snapshot?.profiles[profileIdx]?.slug;
  useEffect(() => {
    setApiProfile(null);
    setDataSource('snapshot');
    if (!slug) return undefined;
    const base = import.meta.env.VITE_API_BASE_URL
      || (['localhost', '127.0.0.1'].includes(window.location.hostname)
        ? 'http://localhost:8080' : null);
    if (!base) return undefined;
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 1200);
    fetch(`${base}/api/profiles/${slug}`, { signal: ctrl.signal })
      .then((r) => { if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.json(); })
      .then((p) => {
        if (isValidProfile(p, slug)) { setApiProfile(normalizeProfile(p)); setDataSource('Java API'); }
      })
      .catch(() => { /* snapshot fallback stays active */ })
      .finally(() => clearTimeout(timer));
    return () => { clearTimeout(timer); ctrl.abort(); };
  }, [slug]);

  if (!snapshot) return <main className="shell"><p className="loading">Loading qtdb snapshot…</p></main>;

  const profile = apiProfile || snapshot.profiles[profileIdx];
  return (
    <main className="shell">
      <div className="glow" aria-hidden="true" />
      <header className="hero">
        <div className="brand">
          <span className="logo" aria-hidden="true">⬡</span>
          <div>
            <h1>qtdb</h1>
            <p>Data resilience, cryptographic inventory &amp; post-quantum readiness</p>
          </div>
          <span className="badge">v{snapshot.qtdb_version} · rules {snapshot.rule_version}</span>
          <span className="badge warn">SIMULATED DATA</span>
          <span className="badge" title="Profile data source: Spring Boot API when reachable, static snapshot otherwise (GitHub Pages demo)">
            source: {dataSource}</span>
        </div>
        <p className="hero-line">
          Which databases put the company at risk — in euros, in regulation, and in
          quantum time — and what to fix first.
        </p>
        <div className="controls-row">
          <div className="segmented" role="group" aria-label="Simulated enterprise profile">
            {snapshot.profiles.map((p, i) => (
              <button key={p.slug} className={i === profileIdx ? 'active' : ''}
                aria-pressed={i === profileIdx}
                onClick={() => setProfileIdx(i)}>{p.name}</button>
            ))}
          </div>
          <div className="segmented" role="group" aria-label="View">
            <button className={view === 'executive' ? 'active' : ''} aria-pressed={view === 'executive'}
              onClick={() => setView('executive')}>Executive · CEO/CFO</button>
            <button className={view === 'technical' ? 'active' : ''} aria-pressed={view === 'technical'}
              onClick={() => setView('technical')}>Technical · CISO/DBA</button>
            <button className={view === 'data' ? 'active' : ''} aria-pressed={view === 'data'}
              onClick={() => setView('data')}>Data engineering · scale</button>
            <button className={view === 'ml' ? 'active' : ''} aria-pressed={view === 'ml'}
              onClick={() => setView('ml')}>ML &amp; stats · SciPy/sklearn</button>
          </div>
        </div>
      </header>

      {view === 'executive' && <Executive profile={profile} />}
      {view === 'technical' && <Technical profile={profile} />}
      {view === 'data' && <DataEngineering bench={snapshot.data_engineering} />}
      {view === 'ml' && <MlStats profile={profile} ml={snapshot.ml_stats} />}

      <footer>
        <p><strong>Honesty note.</strong> {snapshot.disclaimer}</p>
        <p>
          Assumptions are declared in <code>datasets/assumptions.yaml</code> and embedded in the
          snapshot (Monte Carlo seed {snapshot.assumptions.simulation.seed},
          {' '}{snapshot.assumptions.simulation.iterations.toLocaleString('en-GB')} iterations).
          Coverage counts only controls qtdb rules can verify — not formal NIS2/DORA/GDPR/ISO
          compliance. Remediation scripts and regulatory mappings are starting points to
          validate with compliance and test in staging.
        </p>
      </footer>
    </main>
  );
}

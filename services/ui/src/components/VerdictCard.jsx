import React from 'react';

export function VerdictCard({
  verdict,
  evidenceMap = {},
  onChallenge,
  onApplyWhatIf,
  busy = false,
}) {
  if (!verdict) return null;

  const isInsufficient = verdict.verdict === 'INSUFFICIENT_EVIDENCE';

  return (
    <div className="card" data-testid="verdict-card">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
        <div>
          <h3>
            Verdict Card — <code>{verdict.idea_id}</code> (v{verdict.version})
          </h3>
          <span className="subtitle">
            Engine {verdict.versions?.engine} · Rubrics {verdict.versions?.rubrics} · Weights {verdict.versions?.profile_weights}
          </span>
        </div>
        <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
          <span className={`badge badge-${verdict.verdict}`} data-testid="verdict-badge">
            {verdict.verdict}
          </span>
          <span className={`badge badge-${verdict.stability}`} data-testid="stability-badge">
            {verdict.stability}
          </span>
        </div>
      </div>

      <div className="grid-3" style={{ marginTop: 14 }}>
        <div className="card" style={{ marginBottom: 0 }}>
          <div className="subtitle">Weighted Score</div>
          <div style={{ fontSize: '1.6rem', fontWeight: 700 }}>{verdict.score} / 100</div>
          <div className="subtitle">
            T_go={verdict.thresholds?.T_go} · T_no={verdict.thresholds?.T_no} · Floor={verdict.thresholds?.floor}
          </div>
        </div>
        <div className="card" style={{ marginBottom: 0 }}>
          <div className="subtitle">Overall Confidence</div>
          <div style={{ fontSize: '1.6rem', fontWeight: 700 }}>{(verdict.confidence * 100).toFixed(0)}%</div>
          <div className="subtitle">Weakest: {verdict.weakest_dimension}</div>
        </div>
        <div className="card" style={{ marginBottom: 0 }}>
          <div className="subtitle">Sensitivity Runs</div>
          <div style={{ fontSize: '1.6rem', fontWeight: 700 }}>
            {verdict.sensitivity?.flipped || 0} / {verdict.sensitivity?.runs || 0} flipped
          </div>
          <div className="subtitle">
            {verdict.stability === 'BORDERLINE' ? 'Sensitive to small weight/score change' : 'Holds under +/-20% weights'}
          </div>
        </div>
      </div>

      {isInsufficient && (
        <div className="prompt-box" style={{ marginTop: 14 }} data-testid="insufficient-panel">
          <strong>Why INSUFFICIENT EVIDENCE (System abstained instead of guessing):</strong>
          <ul>
            {(verdict.insufficient_reasons || []).map((r, i) => (
              <li key={i}>{r}</li>
            ))}
            {verdict.gate_details?.evidence && <li>{verdict.gate_details.evidence}</li>}
          </ul>
        </div>
      )}

      <h4 style={{ marginTop: 16 }}>Hard Gates (Checked First)</h4>
      <div className="grid-2">
        {Object.entries(verdict.gates || {}).map(([gate, status]) => (
          <div key={gate} style={{ padding: '6px 10px', border: '1px solid var(--border)', borderRadius: 8 }}>
            <strong>{gate}</strong>:{' '}
            <span className={`badge ${status === 'pass' ? 'badge-GO' : 'badge-NO-GO'}`}>{status}</span>
            {verdict.gate_details?.[gate] && (
              <div className="subtitle" style={{ marginTop: 4 }}>{verdict.gate_details[gate]}</div>
            )}
          </div>
        ))}
      </div>

      <h4 style={{ marginTop: 16 }}>Six Dimension Scores & Evidence Citations</h4>
      <table>
        <thead>
          <tr>
            <th>Dimension</th>
            <th>Weight</th>
            <th>Score (0–5)</th>
            <th>Conf</th>
            <th>Evidence & Reason</th>
            <th>Action</th>
          </tr>
        </thead>
        <tbody>
          {(verdict.scores || []).map((s) => (
            <tr key={s.dimension}>
              <td>
                <strong>{s.dimension}</strong>
                <div className="subtitle">{s.rubric_version}</div>
              </td>
              <td>{verdict.weights?.[s.dimension]}%</td>
              <td>{s.abstained ? 'ABSTAIN' : s.score.toFixed(1)}</td>
              <td>{(s.confidence * 100).toFixed(0)}%</td>
              <td>
                <div>{s.reason}</div>
                <div style={{ marginTop: 4 }}>
                  {(s.evidence_ids || []).map((eid) => {
                    const ev = evidenceMap[eid];
                    return ev ? (
                      <a
                        key={eid}
                        className="ev-pill"
                        href={ev.url}
                        target="_blank"
                        rel="noreferrer"
                        title={ev.quote}
                      >
                        {eid} ({ev.source})
                      </a>
                    ) : (
                      <span key={eid} className="ev-pill">{eid}</span>
                    );
                  })}
                </div>
              </td>
              <td>
                {onChallenge && (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => onChallenge(s.dimension, s.reason, s.evidence_ids)}
                  >
                    Challenge
                  </button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      {(verdict.what_would_make_go || []).length > 0 && (
        <div style={{ marginTop: 16 }}>
          <h4>What Would Make This GO?</h4>
          {verdict.what_would_make_go.map((prop, idx) => (
            <div
              key={idx}
              style={{
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                gap: 10,
                padding: '8px 10px',
                border: '1px solid var(--border)',
                borderRadius: 8,
                marginBottom: 6,
              }}
            >
              <div>
                <strong>{prop.change}</strong>
                <div className="subtitle">
                  Projected: {prop.new_score} → {prop.new_verdict} ({prop.new_stability})
                </div>
              </div>
              {onApplyWhatIf && prop.dimension && prop.target_score != null && (
                <button
                  type="button"
                  className="primary"
                  disabled={busy}
                  onClick={() => onApplyWhatIf(prop.dimension, prop.target_score)}
                >
                  Apply & Create v{verdict.version + 1}
                </button>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

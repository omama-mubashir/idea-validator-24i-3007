import React, { useEffect, useState } from 'react';
import { apiRequest, getApiBaseUrl } from './api';
import { VerdictCard } from './components/VerdictCard';

export function App() {
  const [token, setToken] = useState(() => localStorage.getItem('iv_token') || '');
  const [userEmail, setUserEmail] = useState(() => localStorage.getItem('iv_email') || '');
  const [tab, setTab] = useState('validate');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  // Auth form
  const [email, setEmail] = useState('omama@nu.edu.pk');
  const [password, setPassword] = useState('cs4032pass');
  const [authMode, setAuthMode] = useState('login');

  // Profile form (U1)
  const [profile, setProfile] = useState({
    user_id: '',
    skills: ['python', 'react', 'docker'],
    hours_per_week: 12,
    weeks_available: 10,
    team_size: 1,
    compute: 'laptop',
    goal: 'portfolio',
    interests: ['devtools', 'ai_agents'],
    profile_version: 1,
  });
  const [skillsText, setSkillsText] = useState('python, react, docker');
  const [interestsText, setInterestsText] = useState('devtools, ai_agents');
  const [profileSavedMsg, setProfileSavedMsg] = useState('');

  // Validate & Live SSE (U3, U4, U5, U6, U7, U8, U10)
  const [ideaTitle, setIdeaTitle] = useState('Local-first SQLite Schema Diff CLI');
  const [ideaDesc, setIdeaDesc] = useState(
    'A local CLI that compares SQLite migrations offline, detects breaking column drops, and exports safe rollback SQL for indie developers.'
  );
  const [deepSearch, setDeepSearch] = useState(false);
  const [estHours, setEstHours] = useState('');
  const [runState, setRunState] = useState(null);
  const [events, setEvents] = useState([]);
  const [clarifyAnswer, setClarifyAnswer] = useState('');

  // Discover (U2)
  const [nicheWish, setNicheWish] = useState('devtools');
  const [discoverResults, setDiscoverResults] = useState([]);

  // History & Compare (U9)
  const [ideas, setIdeas] = useState([]);
  const [compareLeft, setCompareLeft] = useState('');
  const [compareRight, setCompareRight] = useState('');
  const [compareData, setCompareData] = useState(null);
  const [selectedHistoryVerdict, setSelectedHistoryVerdict] = useState(null);

  // Dashboard & Niches (M7, M13)
  const [dashboard, setDashboard] = useState(null);
  const [niches, setNiches] = useState([]);

  useEffect(() => {
    if (token) {
      loadProfile();
      loadIdeas();
    }
  }, [token]);

  async function loadProfile() {
    try {
      const p = await apiRequest('/profile', { token });
      setProfile(p);
      setSkillsText((p.skills || []).join(', '));
      setInterestsText((p.interests || []).join(', '));
    } catch {
      // ignore if token expired
    }
  }

  async function loadIdeas() {
    try {
      const data = await apiRequest('/ideas', { token });
      setIdeas(data.ideas || []);
    } catch {
      // ignore
    }
  }

  async function handleAuth(e) {
    e.preventDefault();
    setError('');
    setBusy(true);
    try {
      const endpoint = authMode === 'register' ? '/auth/register' : '/auth/login';
      const data = await apiRequest(endpoint, { method: 'POST', body: { email, password } });
      localStorage.setItem('iv_token', data.access_token);
      localStorage.setItem('iv_email', data.user.email);
      setToken(data.access_token);
      setUserEmail(data.user.email);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  function logout() {
    localStorage.removeItem('iv_token');
    localStorage.removeItem('iv_email');
    setToken('');
    setUserEmail('');
  }

  async function saveProfile(e) {
    e.preventDefault();
    setError('');
    setProfileSavedMsg('');
    setBusy(true);
    try {
      const updated = {
        ...profile,
        skills: skillsText.split(',').map((s) => s.trim()).filter(Boolean),
        interests: interestsText.split(',').map((s) => s.trim()).filter(Boolean),
        hours_per_week: Number(profile.hours_per_week),
        weeks_available: Number(profile.weeks_available),
        team_size: Number(profile.team_size),
      };
      const saved = await apiRequest('/profile', { method: 'PUT', body: updated, token });
      setProfile(saved);
      setProfileSavedMsg(`Saved profile v${saved.profile_version}`);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  function attachEventStream(runId) {
    const base = getApiBaseUrl();
    const es = new EventSource(`${base}/runs/${runId}/events`);
    es.onmessage = (msg) => {
      try {
        const parsed = JSON.parse(msg.data);
        setEvents((prev) => [...prev.slice(-40), parsed]);
        if (parsed.run) {
          setRunState(parsed.run);
        }
        if (parsed.done) {
          es.close();
          loadIdeas();
        }
      } catch {
        // ignore heartbeat
      }
    };
    es.onerror = () => {
      es.close();
      pollRunOnce(runId);
    };
  }

  async function pollRunOnce(runId) {
    try {
      const r = await apiRequest(`/runs/${runId}`, { token });
      setRunState(r);
      if (r.status === 'completed') loadIdeas();
    } catch {
      // ignore
    }
  }

  async function submitValidate(e) {
    e.preventDefault();
    setError('');
    setEvents([]);
    setBusy(true);
    try {
      const body = {
        title: ideaTitle,
        description: ideaDesc,
        deep_search: deepSearch,
        estimated_hours: estHours ? Number(estHours) : null,
      };
      const r = await apiRequest('/validate', { method: 'POST', body, token });
      setRunState(r);
      if (r.run_id && r.status !== 'completed') {
        attachEventStream(r.run_id);
      } else {
        loadIdeas();
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function submitClarification(e) {
    e.preventDefault();
    if (!runState?.run_id) return;
    setBusy(true);
    try {
      const r = await apiRequest(`/runs/${runState.run_id}/answer`, {
        method: 'POST',
        body: { answers: { note: clarifyAnswer, estimated_hours: Number(clarifyAnswer) || undefined } },
        token,
      });
      setRunState(r);
      setClarifyAnswer('');
      loadIdeas();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function submitApproval(approved) {
    if (!runState?.run_id) return;
    setBusy(true);
    try {
      const r = await apiRequest(`/runs/${runState.run_id}/approve`, {
        method: 'POST',
        body: { approved },
        token,
      });
      setRunState(r);
      loadIdeas();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleChallenge(dimension, claimText, evidenceIds) {
    const verdictObj = runState?.verdict;
    if (!verdictObj?.idea_id) return;
    setBusy(true);
    try {
      const updated = await apiRequest(`/ideas/${verdictObj.idea_id}/challenge`, {
        method: 'POST',
        body: { dimension, claim_text: claimText, evidence_ids: evidenceIds },
        token,
      });
      setRunState((prev) => ({ ...prev, verdict: updated.verdict, challenge_result: updated.challenge }));
      loadIdeas();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleWhatIf(dimension, newScore) {
    const verdictObj = runState?.verdict;
    if (!verdictObj?.idea_id) return;
    setBusy(true);
    try {
      const updated = await apiRequest(`/ideas/${verdictObj.idea_id}/whatif`, {
        method: 'POST',
        body: { dimension, new_score: newScore, apply_best: false },
        token,
      });
      setRunState((prev) => ({ ...prev, verdict: updated.verdict }));
      loadIdeas();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function submitDiscover(e) {
    e.preventDefault();
    setError('');
    setBusy(true);
    try {
      const r = await apiRequest('/discover', {
        method: 'POST',
        body: { niche_wish: nicheWish, deep_search: false, max_ideas: 3 },
        token,
      });
      setRunState(r);
      setDiscoverResults(r.ranked_ideas || []);
      loadIdeas();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function runCompare() {
    if (!compareLeft || !compareRight) return;
    setError('');
    try {
      const data = await apiRequest(
        `/compare?left=${encodeURIComponent(compareLeft)}&right=${encodeURIComponent(compareRight)}`,
        { token }
      );
      setCompareData(data);
    } catch (err) {
      setError(err.message);
    }
  }

  async function loadOpsAndNiches() {
    try {
      const [d, n] = await Promise.all([
        apiRequest('/dashboard', { token }),
        apiRequest('/niches', { token }),
      ]);
      setDashboard(d);
      setNiches(n.niches || []);
    } catch (err) {
      setError(err.message);
    }
  }

  if (!token) {
    return (
      <div className="shell">
        <header>
          <div>
            <h1>Idea Generator with Go / No-Go</h1>
            <div className="subtitle">CS4032 Semester Project · Omama Mubashir (24I-3007, Section A)</div>
          </div>
        </header>
        {error && <div className="error-box">{error}</div>}
        <div className="card" style={{ maxWidth: 440, margin: '30px auto' }}>
          <h2>{authMode === 'register' ? 'Sign Up' : 'Log In'}</h2>
          <form onSubmit={handleAuth}>
            <label>Email</label>
            <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
            <label>Password</label>
            <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} required />
            <div style={{ display: 'flex', gap: 10 }}>
              <button className="primary" type="submit" disabled={busy}>
                {authMode === 'register' ? 'Create Account' : 'Log In'}
              </button>
              <button
                type="button"
                onClick={() => setAuthMode(authMode === 'register' ? 'login' : 'register')}
              >
                Switch to {authMode === 'register' ? 'Log In' : 'Sign Up'}
              </button>
            </div>
          </form>
        </div>
      </div>
    );
  }

  const evMap = {};
  (runState?.evidence || []).forEach((ev) => {
    evMap[ev.evidence_id] = ev;
  });

  return (
    <div className="shell">
      <header>
        <div>
          <h1>Idea Generator with Go / No-Go</h1>
          <div className="subtitle">
            Signed in as <strong>{userEmail}</strong> · Goal: <strong>{profile.goal}</strong> · Capacity:{' '}
            <strong>{profile.hours_per_week * profile.weeks_available * profile.team_size}h</strong> (v{profile.profile_version})
          </div>
        </div>
        <div className="nav">
          {['validate', 'discover', 'profile', 'history', 'ops'].map((t) => (
            <button
              key={t}
              className={tab === t ? 'active' : ''}
              onClick={() => {
                setTab(t);
                if (t === 'history') loadIdeas();
                if (t === 'ops') loadOpsAndNiches();
              }}
            >
              {t === 'ops' ? 'AgenticOps & Niches' : t.charAt(0).toUpperCase() + t.slice(1)}
            </button>
          ))}
          <button onClick={logout}>Log out</button>
        </div>
      </header>

      {error && <div className="error-box">{error}</div>}

      {tab === 'profile' && (
        <div className="card">
          <h2>Student Profile (U1)</h2>
          <form onSubmit={saveProfile} className="grid-2">
            <div>
              <label>Skills (comma-separated)</label>
              <input value={skillsText} onChange={(e) => setSkillsText(e.target.value)} />
              <label>Interests / Niches</label>
              <input value={interestsText} onChange={(e) => setInterestsText(e.target.value)} />
              <label>Goal</label>
              <select value={profile.goal} onChange={(e) => setProfile({ ...profile, goal: e.target.value })}>
                <option value="startup">startup</option>
                <option value="portfolio">portfolio</option>
                <option value="course_project">course_project</option>
              </select>
            </div>
            <div>
              <label>Hours per week</label>
              <input
                type="number"
                value={profile.hours_per_week}
                onChange={(e) => setProfile({ ...profile, hours_per_week: e.target.value })}
              />
              <label>Weeks available</label>
              <input
                type="number"
                value={profile.weeks_available}
                onChange={(e) => setProfile({ ...profile, weeks_available: e.target.value })}
              />
              <label>Team size</label>
              <input
                type="number"
                value={profile.team_size}
                onChange={(e) => setProfile({ ...profile, team_size: e.target.value })}
              />
              <label>Compute</label>
              <select value={profile.compute} onChange={(e) => setProfile({ ...profile, compute: e.target.value })}>
                <option value="laptop">laptop</option>
                <option value="free_gpu">free_gpu</option>
                <option value="paid">paid</option>
              </select>
            </div>
            <div style={{ gridColumn: '1 / -1', display: 'flex', gap: 12, alignItems: 'center' }}>
              <button type="submit" className="primary" disabled={busy}>Save Profile</button>
              {profileSavedMsg && <span className="badge badge-GO">{profileSavedMsg}</span>}
            </div>
          </form>
        </div>
      )}

      {tab === 'validate' && (
        <>
          <div className="card">
            <h2>Validate an Idea (U5, U6)</h2>
            <form onSubmit={submitValidate}>
              <div className="grid-2">
                <div>
                  <label>Idea Title</label>
                  <input value={ideaTitle} onChange={(e) => setIdeaTitle(e.target.value)} required />
                </div>
                <div>
                  <label>Estimated Build Hours (optional — leave blank to auto-estimate or clarify)</label>
                  <input
                    type="number"
                    placeholder="e.g. 80"
                    value={estHours}
                    onChange={(e) => setEstHours(e.target.value)}
                  />
                </div>
              </div>
              <label>Idea Description</label>
              <textarea rows={3} value={ideaDesc} onChange={(e) => setIdeaDesc(e.target.value)} required />
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
                <label style={{ display: 'flex', alignItems: 'center', gap: 8, margin: 0 }}>
                  <input
                    type="checkbox"
                    style={{ width: 'auto', margin: 0 }}
                    checked={deepSearch}
                    onChange={(e) => setDeepSearch(e.target.checked)}
                  />
                  Request live deep external search via M4+M5 (triggers U4 budget approval above threshold)
                </label>
                <button type="submit" className="primary" disabled={busy}>Run Validation</button>
              </div>
            </form>
          </div>

          {runState && (
            <div className="card">
              <h3>Live Agent Progress (U3) — Run <code>{runState.run_id}</code> [{runState.status}]</h3>
              <div className="subtitle" style={{ marginBottom: 8 }}>
                Active Agent: <strong>{runState.current_agent || 'done'}</strong> · Spend:{' '}
                <strong>${Number(runState.cost_usd || 0).toFixed(4)}</strong> · Cache Hit:{' '}
                <strong>{runState.cache_hit ? 'YES' : 'NO'}</strong>
              </div>

              {runState.status === 'awaiting_approval' && (
                <div className="prompt-box" data-testid="approval-prompt">
                  <strong>Budget Approval Required (U4):</strong> {runState.approval_prompt}
                  <div style={{ display: 'flex', gap: 10, marginTop: 10 }}>
                    <button className="primary" onClick={() => submitApproval(true)} disabled={busy}>
                      Approve Deep Search
                    </button>
                    <button className="warn" onClick={() => submitApproval(false)} disabled={busy}>
                      Decline (Use KB Snapshot Only)
                    </button>
                  </div>
                </div>
              )}

              {runState.status === 'awaiting_clarification' && (
                <div className="prompt-box" data-testid="clarify-prompt">
                  <strong>Clarifying Question (U5 — affects gate/result):</strong> {runState.clarifying_question}
                  <form onSubmit={submitClarification} style={{ display: 'flex', gap: 10, marginTop: 8 }}>
                    <input
                      value={clarifyAnswer}
                      onChange={(e) => setClarifyAnswer(e.target.value)}
                      placeholder="Enter answer (e.g. 60 hours)"
                      required
                      style={{ marginBottom: 0 }}
                    />
                    <button className="primary" type="submit" disabled={busy}>Submit Answer</button>
                  </form>
                </div>
              )}

              <div className="feed">
                {(runState.steps_log || events.map((e) => e.message)).map((line, i) => (
                  <div key={i}>• {typeof line === 'string' ? line : JSON.stringify(line)}</div>
                ))}
              </div>
            </div>
          )}

          <VerdictCard
            verdict={runState?.verdict}
            evidenceMap={evMap}
            onChallenge={handleChallenge}
            onApplyWhatIf={handleWhatIf}
            busy={busy}
          />
        </>
      )}

      {tab === 'discover' && (
        <>
          <div className="card">
            <h2>Discover Ideas from KB Gaps & Debate (U2)</h2>
            <form onSubmit={submitDiscover} style={{ display: 'flex', gap: 10, alignItems: 'end', flexWrap: 'wrap' }}>
              <div style={{ flex: 1, minWidth: 240 }}>
                <label>Niche or topic wish (leave empty for general)</label>
                <input
                  value={nicheWish}
                  onChange={(e) => setNicheWish(e.target.value)}
                  placeholder="e.g. devtools, edtech, sqlite"
                  style={{ marginBottom: 0 }}
                />
              </div>
              <button className="primary" type="submit" disabled={busy}>Discover & Rank Ideas</button>
            </form>
          </div>
          {discoverResults.map((item, idx) => (
            <div key={idx} className="card">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <div>
                  <h3>#{idx + 1} {item.title}</h3>
                  <div className="subtitle">{item.description}</div>
                </div>
                <span className={`badge badge-${item.verdict.verdict}`}>
                  {item.verdict.verdict} ({item.verdict.score})
                </span>
              </div>
              <div style={{ marginTop: 8 }}>
                <strong>Reason:</strong> {item.reason}{' '}
                <button
                  style={{ marginLeft: 10 }}
                  onClick={() => {
                    setRunState({ run_id: item.verdict.run_id, status: 'completed', verdict: item.verdict, evidence: item.evidence || [] });
                    setTab('validate');
                  }}
                >
                  Open Verdict Card
                </button>
              </div>
            </div>
          ))}
        </>
      )}

      {tab === 'history' && (
        <div className="card">
          <h2>Idea History, Versions & Comparison (U9)</h2>
          <table>
            <thead>
              <tr>
                <th>Idea</th>
                <th>Source</th>
                <th>Latest Version</th>
                <th>Verdict</th>
                <th>Score</th>
                <th>Inspect</th>
              </tr>
            </thead>
            <tbody>
              {ideas.map((i) => (
                <tr key={i.idea_id}>
                  <td><strong>{i.title}</strong><div className="subtitle">{i.idea_id}</div></td>
                  <td>{i.source}</td>
                  <td>v{i.latest_version}</td>
                  <td><span className={`badge badge-${i.verdict}`}>{i.verdict}</span></td>
                  <td>{i.score}</td>
                  <td>
                    <button onClick={() => setSelectedHistoryVerdict(i.latest_payload)}>View Card</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>

          {ideas.length >= 2 && (
            <div style={{ marginTop: 18 }}>
              <h3>Compare Two Ideas on All Six Dimensions</h3>
              <div className="grid-3">
                <select value={compareLeft} onChange={(e) => setCompareLeft(e.target.value)}>
                  <option value="">Select Left Idea</option>
                  {ideas.map((i) => (
                    <option key={i.idea_id} value={i.idea_id}>{i.title} ({i.idea_id})</option>
                  ))}
                </select>
                <select value={compareRight} onChange={(e) => setCompareRight(e.target.value)}>
                  <option value="">Select Right Idea</option>
                  {ideas.map((i) => (
                    <option key={i.idea_id} value={i.idea_id}>{i.title} ({i.idea_id})</option>
                  ))}
                </select>
                <button className="primary" onClick={runCompare}>Compare</button>
              </div>
              {compareData && (
                <table style={{ marginTop: 10 }}>
                  <thead>
                    <tr>
                      <th>Dimension</th>
                      <th>{compareData.left.title} (v{compareData.left.version})</th>
                      <th>{compareData.right.title} (v{compareData.right.version})</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(compareData.left.verdict?.scores || []).map((ls) => {
                      const rs = (compareData.right.verdict?.scores || []).find((x) => x.dimension === ls.dimension);
                      return (
                        <tr key={ls.dimension}>
                          <td><strong>{ls.dimension}</strong></td>
                          <td>{ls.score}</td>
                          <td>{rs ? rs.score : '-'}</td>
                        </tr>
                      );
                    })}
                    <tr>
                      <td><strong>Total & Verdict</strong></td>
                      <td>{compareData.left.verdict?.score} ({compareData.left.verdict?.verdict})</td>
                      <td>{compareData.right.verdict?.score} ({compareData.right.verdict?.verdict})</td>
                    </tr>
                  </tbody>
                </table>
              )}
            </div>
          )}

          {selectedHistoryVerdict && (
            <div style={{ marginTop: 18 }}>
              <VerdictCard verdict={selectedHistoryVerdict} />
            </div>
          )}
        </div>
      )}

      {tab === 'ops' && (
        <>
          <div className="card">
            <h2>AgenticOps Telemetry Dashboard (M13)</h2>
            {dashboard ? (
              <div className="grid-3">
                <div className="card" style={{ marginBottom: 0 }}>
                  <div className="subtitle">Runs / Avg Cost per Verdict</div>
                  <div style={{ fontSize: '1.4rem', fontWeight: 700 }}>
                    {dashboard.total_runs} runs · ${Number(dashboard.avg_cost_usd || 0).toFixed(4)}
                  </div>
                </div>
                <div className="card" style={{ marginBottom: 0 }}>
                  <div className="subtitle">Cache Hit Rate / Fallbacks</div>
                  <div style={{ fontSize: '1.4rem', fontWeight: 700 }}>
                    {(Number(dashboard.cache_hit_rate || 0) * 100).toFixed(1)}% · {dashboard.fallbacks || 0} fallbacks
                  </div>
                </div>
                <div className="card" style={{ marginBottom: 0 }}>
                  <div className="subtitle">Blocked Injections / Approvals</div>
                  <div style={{ fontSize: '1.4rem', fontWeight: 700 }}>
                    {dashboard.blocked_injections || 0} blocked · {dashboard.approvals || 0} approvals
                  </div>
                </div>
              </div>
            ) : (
              <div className="subtitle">Loading metrics...</div>
            )}
          </div>
          <div className="card">
            <h2>Niche & Trend Map (M7)</h2>
            <table>
              <thead>
                <tr><th>Niche</th><th>Size</th><th>Trend Slope</th><th>Status</th><th>Top Gap</th></tr>
              </thead>
              <tbody>
                {niches.slice(0, 12).map((n) => (
                  <tr key={n.id}>
                    <td><strong>{n.name}</strong></td>
                    <td>{n.size}</td>
                    <td>{n.trend_slope}</td>
                    <td><span className="badge badge-STABLE">{n.status}</span></td>
                    <td>{n.gaps?.[0]?.gap_summary || '-'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}

export default App;

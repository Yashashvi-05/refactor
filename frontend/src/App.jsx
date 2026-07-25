import React, { useState, useEffect } from 'react';
import './index.css';

const API_BASE = 'https://refactor-backend.onrender.com/api';

export default function App() {
  const [mode, setMode] = useState('url'); // 'url' or 'snippet'
  const [repoUrl, setRepoUrl] = useState('');
  const [snippet, setSnippet] = useState('');
  const [language, setLanguage] = useState('javascript');
  const [jobId, setJobId] = useState(null);
  const [status, setStatus] = useState('');
  const [pipelineProgress, setPipelineProgress] = useState('');
  const [report, setReport] = useState(null);
  const [history, setHistory] = useState([]);
  const [error, setError] = useState(null);
  const [expandedIssues, setExpandedIssues] = useState({});
  const [showModal, setShowModal] = useState(false);
  const [fitnessRules, setFitnessRules] = useState([]);
  const [ruleInput, setRuleInput] = useState('');
  const [dismissedIssues, setDismissedIssues] = useState(new Set());
  const [confidenceFilter, setConfidenceFilter] = useState('all');

  const dismissIssue = (e, id) => {
    e.stopPropagation();
    setDismissedIssues(prev => {
      const next = new Set(prev);
      next.add(id);
      return next;
    });
  };

  const handleAddRule = (e) => {
    e.preventDefault();
    if (!ruleInput.trim()) return;
    const match = ruleInput.match(/^(.*?)\s+must not import\s+(.*?)$/i);
    if (!match) {
      alert("Invalid rule syntax. Use: [source_path] must not import [target_path]");
      return;
    }
    const source = match[1].trim();
    const target = match[2].trim();
    setFitnessRules(prev => [...prev, { id: Date.now(), text: ruleInput, source, target }]);
    setRuleInput('');
  };

  const evaluateRule = (rule) => {
    if (!report?.metrics?.dependency_graph) return [];
    const violations = [];
    for (const [filepath, imports] of Object.entries(report.metrics.dependency_graph)) {
      if (filepath.includes(rule.source)) {
        for (const imp of imports) {
          if (imp.statement && imp.statement.includes(rule.target)) {
            violations.push({ filepath, line: imp.line, statement: imp.statement });
          }
        }
      }
    }
    return violations;
  };

  const getDownstreamDependents = (targetFilepath) => {
    if (!report?.metrics?.dependency_graph) return [];

    const dependents = [];
    // Simplistic module resolution: base filename without extension
    const targetModule = targetFilepath.split(/[/\\]/).pop().split('.')[0];

    for (const [filepath, imports] of Object.entries(report.metrics.dependency_graph)) {
      if (filepath === targetFilepath) continue;

      for (const imp of imports) {
        if (imp.statement && imp.statement.includes(targetModule)) {
          dependents.push(filepath);
          break;
        }
      }
    }
    return dependents;
  };

  const downloadPatch = async (fileIdx = -1, refactIdx = -1) => {
    try {
      const url = `${API_BASE}/jobs/${jobId}/patch?file_idx=${fileIdx}&refact_idx=${refactIdx}`;
      const res = await fetch(url);
      if (!res.ok) throw new Error("Failed to generate patch");
      const blob = await res.blob();
      const objectUrl = window.URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = objectUrl;
      link.setAttribute('download', 'refactor.patch');
      document.body.appendChild(link);
      link.click();
      link.remove();
      setShowModal(true);
    } catch (e) {
      console.error(e);
      alert("Error downloading patch");
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError(null);
    setReport(null);
    setJobId(null);
    setStatus('pending');
    setPipelineProgress('Connecting...');

    try {
      const payload = mode === 'url' ? { mode: 'url', repo_url: repoUrl } : { mode: 'snippet', snippet: snippet, language: language };
      const res = await fetch(`${API_BASE}/analyze`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });

      if (!res.ok) {
        const data = await res.json();
        throw new Error(data.detail || 'Failed to submit');
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder();

      let buffer = '';
      let timer = setTimeout(() => {
        setError("Connection Timed Out");
        setStatus('');
        setPipelineProgress('');
        reader.cancel();
      }, 60000);

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        clearTimeout(timer);

        buffer += decoder.decode(value, { stream: true });
        const parts = buffer.split('\n');
        buffer = parts.pop();

        for (const part of parts) {
          if (!part.trim()) continue;
          try {
            const data = JSON.parse(part);
            if (!data) continue;
            if (data?.status) setStatus(data.status);
            if (data?.progress) setPipelineProgress(data.progress);
            if (data?.job_id) setJobId(data.job_id);

            if (data?.status === 'completed') {
              setReport(data.result);
              if (data?.repo_url) {
                fetch(`${API_BASE}/jobs/history?repo=${encodeURIComponent(data.repo_url)}`)
                  .then(r => r.json())
                  .then(d => setHistory(d?.history || []));
              }
              window.history.pushState({}, '', `/report/${data.job_id}`);
            } else if (data?.status === 'failed') {
              setError(data.error || "Job failed");
              setStatus('');
              setPipelineProgress('');
            }
          } catch (e) {
            console.error("Stream parse error:", e);
          }
        }
      }
    } catch (err) {
      if (err instanceof TypeError || err.message === 'Failed to fetch') {
        setError("Error: Cannot connect to backend server. Is it running?");
      } else {
        setError(err.message || "An unknown error occurred.");
      }
      setStatus('');
      setPipelineProgress('');
    }
  };

  useEffect(() => {
    const path = window.location.pathname;
    if (path.startsWith('/report/')) {
      const id = path.split('/report/')[1];
      setJobId(id);
      fetch(`${API_BASE}/jobs/${id}`)
        .then(res => res.json())
        .then(data => {
          if (data.status === 'completed') {
            setReport(data.result);
            if (data.repo_url) {
              fetch(`${API_BASE}/jobs/history?repo=${encodeURIComponent(data.repo_url)}`)
                .then(r => r.json())
                .then(d => setHistory(d.history || []));
            }
          } else {
            setError('Report not found or not completed.');
          }
        })
        .catch(err => setError(err.message));
    }
  }, []);

  const toggleIssue = (index) => {
    setExpandedIssues(prev => ({ ...prev, [index]: !prev[index] }));
  };

  return (
    <div className="container">
      <header className="header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '10px' }}>
        <div>
          <h1>Refactor</h1>
          <p>Autonomous Code Review & Architecture Analysis</p>
        </div>
        {report && (
          <div style={{ display: 'flex', gap: '15px', alignItems: 'center' }}>
            {history && history.length > 0 && (
              <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-end', fontSize: '0.8rem', color: '#8b949e' }}>
                <div>Session Trend</div>
                <div style={{ display: 'flex', gap: '4px', alignItems: 'flex-end', height: '24px', marginTop: '4px' }}>
                  {history.map((h, i) => (
                    <div key={i} title={`Score: ${h.score}`} style={{
                      width: '12px',
                      height: `${Math.max(10, (h.score / 100) * 24)}px`,
                      background: h.job_id === jobId ? '#58d68d' : '#30363d',
                      borderRadius: '2px'
                    }}></div>
                  ))}
                </div>
              </div>
            )}
            <div style={{ background: '#30363d', padding: '5px 15px', borderRadius: '20px', display: 'flex', alignItems: 'center' }}>
              <span style={{ fontSize: '0.9rem', color: '#8b949e', marginRight: '10px' }}>Health Score</span>
              <strong style={{ fontSize: '1.2rem', color: '#58d68d' }} id="dynamic-score-display">{report.health_score}/100</strong>
            </div>
          </div>
        )}
      </header>

      {!report && (
        <div className="card">
          <div className="tabs">
            <button className={`tab ${mode === 'url' ? 'active' : ''}`} onClick={() => setMode('url')}>GitHub URL</button>
            <button className={`tab ${mode === 'snippet' ? 'active' : ''}`} onClick={() => setMode('snippet')}>Code Snippet</button>
          </div>

          <form onSubmit={handleSubmit}>
            {mode === 'url' ? (
              <div className="input-group">
                <label>Public Repository URL (Shallow clone)</label>
                <input
                  type="url"
                  placeholder="https://github.com/user/repo"
                  value={repoUrl}
                  onChange={(e) => setRepoUrl(e.target.value)}
                  required
                />
              </div>
            ) : (
              <div className="input-group">
                <label>Language</label>
                <select
                  value={language}
                  onChange={(e) => setLanguage(e.target.value)}
                  style={{ marginBottom: '15px', width: '100%', padding: '10px', borderRadius: '5px', border: '1px solid #444c56', background: '#0d1117', color: '#c9d1d9' }}
                >
                  <option value="python">Python</option>
                  <option value="javascript">JavaScript/TypeScript</option>
                  <option value="go">Go</option>
                </select>

                <label>Raw Code Snippet</label>
                <textarea
                  placeholder="Paste your code here..."
                  value={snippet}
                  onChange={(e) => setSnippet(e.target.value)}
                  required
                />
              </div>
            )}
            <button className="btn" type="submit" disabled={status === 'pending' || status === 'processing'}>
              {status === 'pending' || status === 'processing' ? 'Analyzing...' : 'Run Analysis'}
            </button>
            {(status === 'pending' || status === 'processing') && (
              <div style={{ marginTop: '15px', color: 'var(--primary)', textAlign: 'center', fontWeight: 'bold' }}>
                {pipelineProgress || 'Initializing...'}
              </div>
            )}
          </form>

          <div style={{ marginTop: '20px', textAlign: 'center', color: '#8b949e', fontSize: '0.85rem' }}>
            🔒 Trust & Privacy Indicator: Zero code stored. Zero LLM training. 100% Ephemeral.
          </div>

          {error && (
            <div style={{ marginTop: '20px', color: 'var(--danger)' }}>
              <strong>Error:</strong> {error}
            </div>
          )}

          {(status === 'pending' || status === 'processing') && (
            <div style={{ marginTop: '40px', textAlign: 'center' }}>
              <div className="loader"></div>
              <p style={{ marginTop: '20px', color: 'var(--primary)' }}>Agents are processing the codebase...</p>
            </div>
          )}
        </div>
      )}

      {report && (
        <div className="report-view">
          {/* Architectural Fitness Functions */}
          <div className="card" style={{ marginBottom: '30px' }}>
            <h3 style={{ marginTop: 0 }}>Architectural Fitness Functions</h3>
            <p style={{ fontSize: '0.9rem', color: '#8b949e', marginBottom: '15px' }}>Enforce domain boundaries deterministically. E.g., <code>domain/ must not import infrastructure/</code></p>
            <form onSubmit={handleAddRule} style={{ display: 'flex', gap: '10px' }}>
              <input
                type="text"
                placeholder="[source] must not import [target]"
                value={ruleInput}
                onChange={(e) => setRuleInput(e.target.value)}
                style={{ flex: 1 }}
              />
              <button type="submit" className="btn">Add Rule</button>
            </form>

            {fitnessRules.length > 0 && (
              <ul className="issue-list" style={{ marginTop: '20px' }}>
                {fitnessRules.map(rule => {
                  const violations = evaluateRule(rule);
                  const isPass = violations.length === 0;
                  return (
                    <li key={rule.id} className="issue-item" style={{ padding: '15px', display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                      <div>
                        <span style={{ fontSize: '1.2rem', marginRight: '10px' }}>{isPass ? '✅' : '❌'}</span>
                        <strong>{rule.text}</strong>
                        {!isPass && <span style={{ marginLeft: '10px', fontSize: '0.8rem', color: 'var(--danger)' }}>({violations.length} violations found)</span>}
                      </div>
                      <button className="btn" style={{ padding: '4px 8px', fontSize: '0.8rem', background: 'transparent', border: '1px solid #30363d' }} onClick={() => setFitnessRules(prev => prev.filter(r => r.id !== rule.id))}>Remove</button>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>

          {(() => {
            const activeIssues = [];
            report?.ranked_issues?.forEach((file_issue, file_idx) => {
              file_issue.refactors?.forEach((refact, idx) => {
                const globalIdx = `${file_idx}-${idx}`;
                if (!dismissedIssues.has(globalIdx)) {
                  activeIssues.push({ file_issue, refact, globalIdx, file_idx, idx });
                }
              });
            });

            fitnessRules.forEach(rule => {
              const violations = evaluateRule(rule);
              violations.forEach((v, i) => {
                const id = `fitness-${rule.id}-${i}`;
                if (!dismissedIssues.has(id)) {
                  activeIssues.push({
                    isFitness: true,
                    globalIdx: id,
                    file_issue: { filepath: v.filepath },
                    refact: {
                      issue: { issue: `Architectural Violation: ${rule.text}`, confidence: "High" },
                      category: "Architectural Violations",
                      risk_level: "High",
                      diff: { source: "deterministic", explanation: `Line ${v.line}: ${v.statement}`, before_snippet: v.statement, after_snippet: "" }
                    }
                  });
                }
              });
            });

            const dynamicScore = Math.max(0, 100 - activeIssues.reduce((acc, { refact }) => {
              if (refact.risk_level === 'Critical') return acc + 20;
              if (refact.risk_level === 'High') return acc + 10;
              if (refact.risk_level === 'Medium') return acc + 5;
              return acc + 1;
            }, 0));

            // Hack to update header score dynamically
            setTimeout(() => {
              const scoreEl = document.getElementById('dynamic-score-display');
              if (scoreEl) {
                scoreEl.innerText = `${dynamicScore}/100`;
                scoreEl.style.color = dynamicScore > 80 ? '#58d68d' : dynamicScore > 50 ? '#d29922' : '#f85149';
              }
            }, 0);

            const sortedIssues = [...activeIssues].sort((a, b) => {
              const riskWeight = { 'Critical': 4, 'High': 3, 'Medium': 2, 'Low': 1 };
              return (riskWeight[b.refact.risk_level] || 0) - (riskWeight[a.refact.risk_level] || 0);
            });

            return (
              <>
                <div className="card" style={{ marginBottom: '30px' }}>
                  <h2 style={{ marginTop: 0, marginBottom: '20px' }}>Risk Matrix</h2>
                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: '15px' }}>
                    {['Critical', 'High', 'Medium', 'Low'].map(level => {
                      const count = activeIssues.filter(i => i.refact.risk_level === level).length;
                      let color = '#238636';
                      let bg = '#23863610';
                      if (level === 'Critical') { color = '#f85149'; bg = '#f8514910'; }
                      if (level === 'High') { color = '#d29922'; bg = '#d2992210'; }
                      if (level === 'Medium') { color = '#e3b341'; bg = '#e3b34110'; }

                      return (
                        <div key={level} style={{ background: bg, border: `1px solid ${color}`, borderRadius: '8px', padding: '15px', textAlign: 'center' }}>
                          <div style={{ fontSize: '2.5rem', fontWeight: 'bold', color }}>{count}</div>
                          <div style={{ color: '#8b949e', fontSize: '1rem', marginTop: '5px' }}>{level} Risk</div>
                        </div>
                      );
                    })}
                  </div>

                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: '15px', marginTop: '15px' }}>
                    {['Structural Complexity', 'Architectural Violations', 'Duplication', 'Dead Code'].map(cat => {
                      const count = activeIssues.filter(i => i.refact.category === cat).length;
                      return (
                        <div key={cat} style={{ textAlign: 'center', background: '#0d1117', padding: '10px', borderRadius: '6px', border: '1px solid #30363d' }}>
                          <div style={{ fontSize: '1.2rem', fontWeight: 'bold' }}>{count}</div>
                          <div style={{ color: '#8b949e', fontSize: '0.8rem' }}>{cat}</div>
                        </div>
                      );
                    })}
                  </div>
                </div>

                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: '30px', flexWrap: 'wrap', gap: '10px' }}>
                  <h3 style={{ margin: 0 }}>Ranked Actionable Issues & Refactors</h3>
                  <div style={{ display: 'flex', gap: '8px' }}>
                    {[
                      { id: 'all', label: 'All Findings' },
                      { id: 'high', label: 'High Confidence' },
                      { id: 'critical', label: 'Critical & High Risk' },
                      { id: 'ai', label: 'AI Suggestions Only' }
                    ].map(tab => (
                      <button
                        key={tab.id}
                        type="button"
                        onClick={() => setConfidenceFilter(tab.id)}
                        style={{
                          padding: '6px 12px',
                          borderRadius: '16px',
                          border: '1px solid #30363d',
                          background: confidenceFilter === tab.id ? '#1f6feb' : '#0d1117',
                          color: confidenceFilter === tab.id ? '#ffffff' : '#8b949e',
                          fontSize: '0.8rem',
                          cursor: 'pointer'
                        }}
                      >
                        {tab.label}
                      </button>
                    ))}
                  </div>
                </div>

                {sortedIssues.filter(({ refact }) => {
                  if (confidenceFilter === 'high') return refact.diff?.source === 'deterministic' || refact.issue?.confidence?.toLowerCase() === 'high';
                  if (confidenceFilter === 'critical') return refact.risk_level === 'Critical' || refact.risk_level === 'High';
                  if (confidenceFilter === 'ai') return refact.diff?.source !== 'deterministic';
                  return true;
                }).length > 0 ? (
                  <ul className="issue-list" style={{ marginTop: '15px' }}>
                    {sortedIssues.filter(({ refact }) => {
                      if (confidenceFilter === 'high') return refact.diff?.source === 'deterministic' || refact.issue?.confidence?.toLowerCase() === 'high';
                      if (confidenceFilter === 'critical') return refact.risk_level === 'Critical' || refact.risk_level === 'High';
                      if (confidenceFilter === 'ai') return refact.diff?.source !== 'deterministic';
                      return true;
                    }).map(({ file_issue, refact, globalIdx, file_idx, idx, isFitness }) => {
                      const isDeterministic = refact.diff?.source === 'deterministic';
                      const isExpanded = expandedIssues.hasOwnProperty(globalIdx) ? expandedIssues[globalIdx] : isDeterministic;
                      const aiRevealedKey = `ai-reveal-${globalIdx}`;
                      const isAiRevealed = expandedIssues[aiRevealedKey];

                      // Risk styling
                      let riskColor = '#238636';
                      if (refact.risk_level === 'Critical') riskColor = '#f85149';
                      if (refact.risk_level === 'High') riskColor = '#d29922';
                      if (refact.risk_level === 'Medium') riskColor = '#e3b341';

                      return (
                        <li key={globalIdx} className="issue-item">
                          <div className="issue-header" onClick={() => toggleIssue(globalIdx)}>
                            <div className="issue-title" style={{ display: 'flex', alignItems: 'center' }}>
                              <span style={{ padding: '2px 8px', borderRadius: '12px', background: `${riskColor}20`, color: riskColor, border: `1px solid ${riskColor}`, fontSize: '0.8rem', marginRight: '10px' }}>
                                {refact.risk_level} Risk
                              </span>
                              {refact.issue.issue}
                              {isDeterministic ? (
                                <span style={{ fontSize: '0.8rem', color: '#58d68d', marginLeft: '10px', background: '#23863620', padding: '2px 8px', borderRadius: '12px', border: '1px solid #238636' }}>
                                  ✅ Deterministic
                                </span>
                              ) : (
                                <span style={{ fontSize: '0.8rem', color: '#d29922', marginLeft: '10px', background: '#d2992220', padding: '2px 8px', borderRadius: '12px', border: '1px solid #d29922' }}>
                                  ✨ AI Suggested
                                </span>
                              )}
                            </div>
                            <div style={{ display: 'flex', alignItems: 'center' }}>
                              <button className="btn" style={{ padding: '4px 10px', fontSize: '0.8rem', background: 'transparent', color: '#8b949e', border: '1px solid #30363d', marginRight: '15px' }} onClick={(e) => dismissIssue(e, globalIdx)}>
                                ✕ Dismiss
                              </button>
                              {isExpanded ? '▲' : '▼'}
                            </div>
                          </div>

                          {isExpanded && (
                            <div className="diff-container" style={{ borderLeft: `4px solid ${isDeterministic ? '#238636' : '#30363d'}` }}>
                              <p><strong>File:</strong> {file_issue.filepath}</p>

                              {!isFitness && (() => {
                                const dependents = getDownstreamDependents(file_issue.filepath);
                                const hasBlastRadius = dependents.length > 0;
                                return (
                                  <div style={{ margin: '15px 0', padding: '10px', borderRadius: '6px', border: `1px solid ${hasBlastRadius ? '#d29922' : '#238636'}`, background: '#0d1117' }}>
                                    <div style={{ display: 'flex', alignItems: 'center', cursor: hasBlastRadius ? 'pointer' : 'default' }} onClick={() => hasBlastRadius && toggleIssue(`blast-${globalIdx}`)}>
                                      <span style={{ marginRight: '10px', fontSize: '1.2rem' }}>{hasBlastRadius ? '⚠️' : '✅'}</span>
                                      <strong style={{ color: hasBlastRadius ? '#d29922' : '#58d68d' }}>
                                        {hasBlastRadius ? `Blast Radius: ${dependents.length} downstream files` : `Safe to modify (0 downstream dependencies)`}
                                      </strong>
                                      {hasBlastRadius && <span style={{ marginLeft: 'auto' }}>{expandedIssues[`blast-${globalIdx}`] ? '▲' : '▼'}</span>}
                                    </div>

                                    {hasBlastRadius && expandedIssues[`blast-${globalIdx}`] && (
                                      <ul style={{ marginTop: '10px', color: '#8b949e', fontSize: '0.9rem', paddingLeft: '20px' }}>
                                        {dependents.map((dep, i) => (
                                          <li key={i}>{dep}</li>
                                        ))}
                                      </ul>
                                    )}
                                  </div>
                                );
                              })()}

                              {refact.issue.description && <p><strong>Description:</strong> {refact.issue.description}</p>}
                              {refact.issue.counter_consideration && <p style={{ color: 'var(--warning)', fontSize: '0.9rem' }}><strong>Counter-consideration:</strong> {refact.issue.counter_consideration}</p>}

                              {refact.diff && (
                                <>
                                  {isDeterministic ? (
                                    <div style={{ marginTop: '15px' }}>
                                      <div style={{ background: '#23863620', color: '#58d68d', padding: '10px', borderRadius: '6px', marginBottom: '15px', border: '1px solid #238636' }}>
                                        ✅ <strong>Deterministic Fix:</strong> {refact.diff.explanation}
                                      </div>
                                      {!isFitness && (
                                        <div style={{ marginBottom: '15px' }}>
                                          <button className="btn" onClick={() => downloadPatch(file_idx, idx)}>Apply this Refactor</button>
                                        </div>
                                      )}
                                      <div className="diff-block" style={{ border: '1px solid #238636' }}>
                                        <div className="diff-side diff-before">
                                          <div className="diff-side-title">Before</div>
                                          <pre>{refact.diff.before_snippet}</pre>
                                        </div>
                                        {refact.diff.after_snippet && (
                                          <div className="diff-side diff-after">
                                            <div className="diff-side-title">After</div>
                                            <pre>{refact.diff.after_snippet}</pre>
                                          </div>
                                        )}
                                      </div>
                                    </div>
                                  ) : (
                                    <div style={{ marginTop: '15px' }}>
                                      {!isAiRevealed ? (
                                        <button
                                          className="btn"
                                          style={{ background: 'transparent', borderColor: '#8a2be2', color: '#8a2be2' }}
                                          onClick={() => toggleIssue(aiRevealedKey)}
                                        >
                                          ✨ Generate AI Diff (Experimental)
                                        </button>
                                      ) : (
                                        <div style={{ border: '1px solid #d29922', borderRadius: '6px', padding: '15px', background: '#d2992205' }}>
                                          <div style={{ background: '#d29922', color: '#000', padding: '10px', borderRadius: '4px', marginBottom: '15px', fontWeight: 'bold' }}>
                                            ⚠️ Unverified AI Suggestion — requires human review and test coverage before applying.
                                          </div>
                                          <div style={{ marginBottom: '15px', display: 'flex', alignItems: 'center' }}>
                                            <strong style={{ color: '#e3b341', marginRight: '10px' }}>Correctness Confidence:</strong>
                                            <div style={{ flex: 1, background: '#30363d', height: '10px', borderRadius: '5px', overflow: 'hidden' }} title="Score based on AST syntax validation and AI semantic review (not unit tests)">
                                              <div style={{ width: `${refact.diff.correctness_score || 0}%`, background: (refact.diff.correctness_score || 0) > 80 ? '#58d68d' : (refact.diff.correctness_score || 0) > 50 ? '#d29922' : '#f85149', height: '100%' }}></div>
                                            </div>
                                            <span style={{ marginLeft: '10px', fontSize: '0.9rem', color: '#8b949e' }} title="Score based on AST syntax validation and AI semantic review (not unit tests)">{refact.diff.correctness_score || 0}%</span>
                                          </div>
                                          <div className="explanation" style={{ color: '#e3b341' }}>
                                            <strong>AI Refactor Plan:</strong> {refact.diff.explanation}
                                          </div>
                                          <div style={{ marginTop: '15px', marginBottom: '15px' }}>
                                            <button className="btn" style={{ background: '#d29922', color: '#000', borderColor: '#d29922' }} onClick={() => downloadPatch(file_idx, idx)}>Apply AI Refactor</button>
                                          </div>
                                          <div className="diff-block" style={{ border: '1px solid #d29922' }}>
                                            <div className="diff-side diff-before">
                                              <div className="diff-side-title">Before</div>
                                              <pre>{refact.diff.before_snippet}</pre>
                                            </div>
                                            <div className="diff-side diff-after">
                                              <div className="diff-side-title">After</div>
                                              <pre>{refact.diff.after_snippet}</pre>
                                            </div>
                                          </div>
                                        </div>
                                      )}
                                    </div>
                                  )}
                                </>
                              )}
                            </div>
                          )}
                        </li>
                      );
                    })}
                  </ul>
                ) : (
                  <div className="card" style={{ textAlign: 'center', padding: '40px' }}>
                    <h2 style={{ fontSize: '2rem', marginBottom: '10px' }}>🎉 No refactoring needed!</h2>
                    <p>Your codebase passed all checks and looks great. Zero issues identified.</p>
                  </div>
                )}
              </>
            );
          })()}
          <button className="btn" style={{ width: '100%', marginTop: '20px' }} onClick={() => setReport(null)}>
            Run Another Analysis
          </button>
        </div>
      )}

      {showModal && (
        <div className="modal-overlay" style={{ position: 'fixed', top: 0, left: 0, right: 0, bottom: 0, backgroundColor: 'rgba(0,0,0,0.7)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 1000 }}>
          <div className="card" style={{ maxWidth: '600px', width: '100%', border: '1px solid #30363d' }}>
            <h2 style={{ marginTop: 0 }}>How to apply this patch</h2>
            <p>1. Move the downloaded <code>refactor.patch</code> file to the root of your repository.</p>
            <p>2. Open your terminal in the repository root.</p>
            <p>3. Run the following command to apply the changes:</p>
            <pre style={{ background: '#0d1117', padding: '15px', borderRadius: '8px', color: '#58d68d', border: '1px solid #30363d', overflowX: 'auto' }}>
              git apply refactor.patch
            </pre>
            <div style={{ marginTop: '15px', padding: '15px', background: '#0d1117', borderRadius: '6px', border: '1px solid #30363d' }}>
              <strong style={{ color: '#58d68d' }}>✨ Create Draft PR with GitHub CLI:</strong>
              <pre style={{ background: '#161b22', padding: '10px', borderRadius: '4px', color: '#c9d1d9', marginTop: '8px', overflowX: 'auto', border: '1px solid #30363d', fontSize: '0.85rem', whiteSpace: 'pre-wrap' }}>
                git checkout -b refactor/automated-improvements{"\n"}
                git apply refactor.patch{"\n"}
                git commit -am "Refactor: apply automated architecture improvements"{"\n"}
                gh pr create --draft --title "Refactor: Automated Architecture Improvements" --body "Automated refactoring generated by Refactor 4-agent analysis engine."
              </pre>
            </div>
            <p style={{ fontSize: '0.9rem', color: '#8b949e', marginTop: '15px' }}>Note: If you have conflicting local changes, you can use <code>git apply --3way refactor.patch</code> or <code>git apply --reject refactor.patch</code>.</p>
            <button className="btn" style={{ width: '100%', marginTop: '15px' }} onClick={() => setShowModal(false)}>Got it</button>
          </div>
        </div>
      )}
    </div>
  );
}

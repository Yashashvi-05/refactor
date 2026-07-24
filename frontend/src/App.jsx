import React, { useState, useEffect } from 'react';
import './index.css';

const API_BASE = 'http://localhost:8000/api';

export default function App() {
  const [mode, setMode] = useState('url'); // 'url' or 'snippet'
  const [url, setUrl] = useState('');
  const [snippet, setSnippet] = useState('');
  const [jobId, setJobId] = useState(null);
  const [status, setStatus] = useState('');
  const [report, setReport] = useState(null);
  const [error, setError] = useState(null);
  const [expandedIssues, setExpandedIssues] = useState({});
  const [showModal, setShowModal] = useState(false);
  const [fitnessRules, setFitnessRules] = useState([]);
  const [ruleInput, setRuleInput] = useState('');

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
    setStatus('Submitting...');

    try {
      const payload = mode === 'url' ? { github_url: url } : { snippet: snippet, language: 'python' };
      const res = await fetch(`${API_BASE}/analyze`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Failed to submit');
      setJobId(data.job_id);
      setStatus('pending');
    } catch (err) {
      setError(err.message);
      setStatus('');
    }
  };

  useEffect(() => {
    let interval;
    if (jobId && (status === 'pending' || status === 'processing')) {
      interval = setInterval(async () => {
        try {
          const res = await fetch(`${API_BASE}/jobs/${jobId}`);
          const data = await res.json();
          setStatus(data.status);
          if (data.status === 'completed') {
            setReport(data.result);
            clearInterval(interval);
          } else if (data.status === 'failed') {
            setError(data.error);
            clearInterval(interval);
          }
        } catch (err) {
          console.error(err);
        }
      }, 2000);
    }
    return () => clearInterval(interval);
  }, [jobId, status]);

  const toggleIssue = (index) => {
    setExpandedIssues(prev => ({ ...prev, [index]: !prev[index] }));
  };

  return (
    <div className="container">
      <header className="header">
        <h1>Refactor</h1>
        <p>Autonomous Code Review & Architecture Analysis</p>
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
                  value={url} 
                  onChange={(e) => setUrl(e.target.value)} 
                  required 
                />
              </div>
            ) : (
              <div className="input-group">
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
          </form>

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
          <div className="card">
            <div className="score-display">
              <div>
                <h2 style={{ margin: '0 0 10px 0' }}>Codebase Health</h2>
                <p style={{ margin: 0, fontSize: '1.1rem', maxWidth: '500px' }}>{report.executive_summary}</p>
              </div>
              <div className="score-circle" style={{ '--score': report.health_score }}>
                <span className="score-value">{report.health_score}</span>
              </div>
            </div>
            
            {/* Compute whether there are actual refactors */}
            {(() => {
              const hasRefactors = report.ranked_issues?.some(issue => issue.refactors && issue.refactors.length > 0);
              return (
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '10px' }}>
                   <p style={{fontSize: '0.9rem', color: '#8b949e', margin: 0}}>Analyzed {report.metrics?.files?.length || 0} files. Found {report.metrics?.duplicates?.length || 0} duplicate blocks and {report.metrics?.cycles?.length || 0} dependency cycles.</p>
                   {hasRefactors && (
                     <button className="btn" onClick={() => downloadPatch(-1, -1)}>Download All as Patch</button>
                   )}
                </div>
              );
            })()}
          </div>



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
                    <li key={rule.id} className="issue-item" style={{ padding: '15px' }}>
                      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                        <div>
                          <span style={{ fontSize: '1.2rem', marginRight: '10px' }}>{isPass ? '✅' : '❌'}</span>
                          <strong>{rule.text}</strong>
                        </div>
                        <button className="btn" style={{ padding: '4px 8px', fontSize: '0.8rem', background: 'transparent', border: '1px solid #30363d' }} onClick={() => setFitnessRules(prev => prev.filter(r => r.id !== rule.id))}>Remove</button>
                      </div>
                      
                      {!isPass && (
                        <div style={{ marginTop: '15px', padding: '10px', background: '#0d1117', borderRadius: '6px' }}>
                          <p style={{ margin: '0 0 10px 0', fontSize: '0.9rem', color: 'var(--danger)' }}>Violations Found:</p>
                          {violations.map((v, i) => (
                            <div key={i} style={{ fontSize: '0.85rem', marginBottom: '5px', paddingLeft: '10px', borderLeft: '2px solid var(--danger)' }}>
                              <code>{v.filepath}:{v.line}</code> - {v.statement}
                            </div>
                          ))}
                        </div>
                      )}
                    </li>
                  );
                })}
              </ul>
            )}
          </div>

          <h3>Ranked Actionable Issues & Refactors</h3>
          {report.ranked_issues?.some(issue => issue.refactors && issue.refactors.length > 0) ? (
            <ul className="issue-list">
              {report.ranked_issues.map((file_issue, file_idx) => (
                <div key={file_idx}>
                  {file_issue.refactors?.map((refact, idx) => {
                    const globalIdx = `${file_idx}-${idx}`;
                    const isDeterministic = refact.diff?.source === 'deterministic';
                    const isExpanded = expandedIssues.hasOwnProperty(globalIdx) ? expandedIssues[globalIdx] : isDeterministic;
                    
                    const aiRevealedKey = `ai-reveal-${globalIdx}`;
                    const isAiRevealed = expandedIssues[aiRevealedKey];
                    
                    return (
                      <li key={globalIdx} className="issue-item">
                        <div className="issue-header" onClick={() => toggleIssue(globalIdx)}>
                          <div className="issue-title">
                            {refact.issue.issue} 
                            <span style={{ fontSize: '0.8rem', color: '#8b949e', marginLeft: '10px', background: '#30363d', padding: '2px 8px', borderRadius: '12px' }}>
                              {refact.issue.confidence} Confidence
                            </span>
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
                          <div>{isExpanded ? '▲' : '▼'}</div>
                        </div>
                        
                        {isExpanded && (
                          <div className="diff-container" style={{ borderLeft: isDeterministic ? '4px solid #238636' : '4px solid #30363d' }}>
                            <p><strong>File:</strong> {file_issue.filepath}</p>
                            
                            {/* Blast Radius Component */}
                            {(() => {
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

                            <p><strong>Description:</strong> {refact.issue.description}</p>
                            <p style={{ color: 'var(--warning)', fontSize: '0.9rem' }}><strong>Counter-consideration:</strong> {refact.issue.counter_consideration}</p>
                            
                            {refact.diff && (
                              <>
                                {isDeterministic ? (
                                  <div style={{ marginTop: '15px' }}>
                                    <div style={{ background: '#23863620', color: '#58d68d', padding: '10px', borderRadius: '6px', marginBottom: '15px', border: '1px solid #238636' }}>
                                      ✅ <strong>Deterministic Fix:</strong> {refact.diff.explanation}
                                    </div>
                                    <div style={{ marginBottom: '15px' }}>
                                      <button className="btn" onClick={() => downloadPatch(file_idx, idx)}>Apply this Refactor</button>
                                    </div>
                                    <div className="diff-block" style={{ border: '1px solid #238636' }}>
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
                                        <div style={{marginTop: '15px', marginBottom: '15px'}}>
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
                </div>
              ))}
            </ul>
          ) : (
            <div className="card" style={{ textAlign: 'center', padding: '40px' }}>
              <h2 style={{ fontSize: '2rem', marginBottom: '10px' }}>🎉 No refactoring needed!</h2>
              <p>Your code passed all structural checks and looks great.</p>
            </div>
          )}
          
          <button className="btn" style={{ width: '100%', marginTop: '20px' }} onClick={() => setReport(null)}>
            Run Another Analysis
          </button>
        </div>
      )}

      {showModal && (
        <div className="modal-overlay" style={{ position: 'fixed', top: 0, left: 0, right: 0, bottom: 0, backgroundColor: 'rgba(0,0,0,0.7)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 1000 }}>
          <div className="card" style={{ maxWidth: '600px', width: '100%', border: '1px solid #30363d' }}>
            <h2 style={{marginTop: 0}}>How to apply this patch</h2>
            <p>1. Move the downloaded <code>refactor.patch</code> file to the root of your repository.</p>
            <p>2. Open your terminal in the repository root.</p>
            <p>3. Run the following command to apply the changes:</p>
            <pre style={{ background: '#0d1117', padding: '15px', borderRadius: '8px', color: '#58d68d', border: '1px solid #30363d' }}>
              git apply refactor.patch
            </pre>
            <p style={{ fontSize: '0.9rem', color: '#8b949e' }}>Note: If you have conflicting local changes, you can use <code>git apply --3way refactor.patch</code> or <code>git apply --reject refactor.patch</code>.</p>
            <button className="btn" style={{ width: '100%', marginTop: '20px' }} onClick={() => setShowModal(false)}>Got it</button>
          </div>
        </div>
      )}
    </div>
  );
}

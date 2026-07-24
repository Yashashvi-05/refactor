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
            <div>
               <p style={{fontSize: '0.9rem', color: '#8b949e'}}>Analyzed {report.metrics?.files?.length || 0} files. Found {report.metrics?.duplicates?.length || 0} duplicate blocks and {report.metrics?.cycles?.length || 0} dependency cycles.</p>
            </div>
          </div>

          <h3>Ranked Actionable Issues & Refactors</h3>
          {report.ranked_issues && report.ranked_issues.length > 0 ? (
            <ul className="issue-list">
              {report.ranked_issues.map((file_issue, file_idx) => (
                <div key={file_idx}>
                  {file_issue.refactors?.map((refact, idx) => {
                    const globalIdx = `${file_idx}-${idx}`;
                    const isExpanded = expandedIssues[globalIdx];
                    return (
                      <li key={globalIdx} className="issue-item">
                        <div className="issue-header" onClick={() => toggleIssue(globalIdx)}>
                          <div className="issue-title">
                            {refact.issue.issue} 
                            <span style={{ fontSize: '0.8rem', color: '#8b949e', marginLeft: '10px', background: '#30363d', padding: '2px 8px', borderRadius: '12px' }}>
                              {refact.issue.confidence} Confidence
                            </span>
                          </div>
                          <div>{isExpanded ? '▲' : '▼'}</div>
                        </div>
                        
                        {isExpanded && (
                          <div className="diff-container">
                            <p><strong>File:</strong> {file_issue.filepath}</p>
                            <p><strong>Description:</strong> {refact.issue.description}</p>
                            <p style={{ color: 'var(--warning)', fontSize: '0.9rem' }}><strong>Counter-consideration:</strong> {refact.issue.counter_consideration}</p>
                            
                            {refact.diff && (
                              <>
                                <div className="explanation">
                                  <strong>Refactor Plan:</strong> {refact.diff.explanation}
                                </div>
                                <div className="diff-block">
                                  <div className="diff-side diff-before">
                                    <div className="diff-side-title">Before</div>
                                    <pre>{refact.diff.before_snippet}</pre>
                                  </div>
                                  <div className="diff-side diff-after">
                                    <div className="diff-side-title">After</div>
                                    <pre>{refact.diff.after_snippet}</pre>
                                  </div>
                                </div>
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
              <p>No critical refactoring suggestions found.</p>
            </div>
          )}
          
          <button className="btn" style={{ width: '100%', marginTop: '20px' }} onClick={() => setReport(null)}>
            Run Another Analysis
          </button>
        </div>
      )}
    </div>
  );
}

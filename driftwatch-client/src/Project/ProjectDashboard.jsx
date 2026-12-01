import React, { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import axios from 'axios';
import './project.css';
import './MonitoringPages.css';

const API = 'http://127.0.0.1:8000';

function getList(data, keys) {
  if (Array.isArray(data)) return data;
  for (const key of keys) {
    if (Array.isArray(data?.[key])) return data[key];
  }
  return [];
}

function ProjectDashboard() {
  const { projectId } = useParams();
  const [project, setProject] = useState(null);
  const [drift, setDrift] = useState([]);
  const [performance, setPerformance] = useState({});
  const [alerts, setAlerts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    const controller = new AbortController();

    async function loadDashboard() {
      const token = localStorage.getItem('access_token');

      if (!token) {
        setError('Please sign in to view this project.');
        setLoading(false);
        return;
      }

      console.log('token', token)

      const config = {
        headers: { Authorization: `Bearer ${token}` },
        signal: controller.signal,
      };

      try {
        const responses = await Promise.allSettled([
          axios.get(`${API}/projects/${projectId}`, config),
          axios.get(`${API}/api/v1/projects/${projectId}/drift-results`, config),
          axios.get(`${API}/api/v1/projects/${projectId}/performance`, config),
          // Change this path if your backend uses a different alerts route.
          axios.get(`${API}/api/v1/projects/${projectId}/monitoring/alerts
        ]);`, config),
        ]);

        console.log('dashboard response', responses)

        if (responses[0].status === 'rejected') throw responses[0].reason;

        setProject(responses[0].value.data);

        if (responses[1].status === 'fulfilled') {
          setDrift(getList(responses[1].value.data, ['results', 'drift_results']));
        }

        if (responses[2].status === 'fulfilled') {
          setPerformance(responses[2].value.data || {});
        }

        // if (responses[3].status === 'fulfilled') {
        //   setAlerts(getList(responses[3].value.data, ['alerts', 'events']));
        // }
      } catch (err) {
        if (!controller.signal.aborted) {
          const detail = err.response?.data?.detail;
          setError(Array.isArray(detail) ? detail.join(', ') : detail || err.message);
        }
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }

    loadDashboard();
    return () => controller.abort();
  }, [projectId]);

  const metrics = performance.metrics || performance.summary || performance;
  const metricEntries = Object.entries(metrics).filter(
    ([, value]) => ['number', 'string'].includes(typeof value)
  );

  if (loading) return <main className="monitor-message">Loading dashboard…</main>;

  if (!project) {
    return (
      <main className="monitor-message">
        <p>{error || 'Project could not be loaded.'}</p>
        <Link to="/dashboard">Back to projects</Link>
      </main>
    );
  }

  return (
    <div className="projects-app">
      <aside className="projects-sidebar">
        <Link className="projects-brand" to="/projects">Driftwatch</Link>
        <p className="sidebar-caption">WORKSPACE</p>
        <nav className="sidebar-nav">
          <Link className="nav-item" to="/dashboard">Projects</Link>
          <a className="nav-item active" href="#drift">Monitoring</a>
          <a className="nav-item" href="#alerts">Alerts</a>
        </nav>
      </aside>

      <main className="projects-main">
        <header className="projects-topbar">
          <div className="breadcrumbs">
            <Link to="/projects">Projects</Link>
            <span>/</span>
            <strong>{project.name}</strong>
          </div>
        </header>

        <section className="projects-content monitor-content">
          <div className="monitor-heading">
            <div>
              <p className="page-kicker">MODEL MONITORING</p>
              <h1>{project.name}</h1>
              <p className="page-description">Drift, performance, and recent alerts.</p>
            </div>
            <Link className="new-project-button" to={`/projects/${projectId}/upload`}>
              Upload production data
            </Link>
          </div>

          {error && <p className="monitor-error">{error}</p>}

          <div className="monitor-metrics">
            <article className="overview-card">
              <span className="overview-label">Project status</span>
              <strong>{project.status}</strong>
            </article>
            <article className="overview-card">
              <span className="overview-label">Drift results</span>
              <strong>{drift.length}</strong>
            </article>
            <article className="overview-card">
              <span className="overview-label">Alerts</span>
              <strong>{alerts.length}</strong>
            </article>
          </div>

          <div className="monitor-panels">
            <section className="monitor-panel monitor-panel-wide" id="drift">
              <h2>Drift by feature</h2>
              {drift.length ? (
                <div className="drift-table-wrap">
                  <table className="drift-table">
                    <thead>
                      <tr>
                        <th>Feature</th><th>Metric</th><th>Score</th>
                        <th>p-value</th><th>Severity</th>
                      </tr>
                    </thead>
                    <tbody>
                      {drift.map((row, index) => (
                        <tr key={row.id || `${row.column_name}-${index}`}>
                          <td>{row.column_name || row.feature_name || '—'}</td>
                          <td>{row.metric || '—'}</td>
                          <td>{row.score ?? '—'}</td>
                          <td>{row.p_value ?? row.pvalue ?? '—'}</td>
                          <td>{row.severity || '—'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : <p className="monitor-empty">No drift results yet.</p>}
            </section>

            <section className="monitor-panel" id="performance">
              <h2>Performance</h2>
              {metricEntries.length ? metricEntries.map(([key, value]) => (
                <div className="performance-row" key={key}>
                  <span>{key.replaceAll('_', ' ')}</span>
                  <strong>{typeof value === 'number' ? value.toFixed(3) : value}</strong>
                </div>
              )) : <p className="monitor-empty">No performance metrics yet.</p>}
            </section>

            <section className="monitor-panel" id="alerts">
              <h2>Recent alerts</h2>
              {alerts.length ? alerts.map((alert, index) => (
                <article className="alert-item" key={alert.id || index}>
                  <strong>{alert.title || alert.message || alert.type || 'Alert'}</strong>
                  <span>{alert.severity || ''} {alert.created_at || alert.timestamp || ''}</span>
                </article>
              )) : <p className="monitor-empty">No alerts yet.</p>}
            </section>
          </div>
        </section>
      </main>
    </div>
  );
}

export default ProjectDashboard;
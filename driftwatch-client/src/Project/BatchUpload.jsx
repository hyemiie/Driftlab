import React, { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import axios from 'axios';
import './project.css';
import './MonitoringPages.css';

const API = 'http://127.0.0.1:8000/api/v1';

function BatchUpload() {
  const { projectId } = useParams();
  const [file, setFile] = useState(null);
  const [windowSize, setWindowSize] = useState('');
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState(null);

  async function submitUpload(event) {
    event.preventDefault();
    setError('');
    setResult(null);

    if (!file) {
      setError('Choose a CSV file first.');
      return;
    }

    const token = localStorage.getItem('access_token');
    if (!token) {
      setError('Please sign in before uploading.');
      return;
    }

    const formData = new FormData();
    formData.append('file', file);

    try {
      setUploading(true);
      const query = windowSize
        ? `?window_size=${encodeURIComponent(windowSize)}`
        : '';

      const response = await axios.post(
        `${API}/projects/${projectId}/batches${query}`,
        formData,
        { headers: { Authorization: `Bearer ${token}` } }
      );

      setResult(response.data);
    } catch (err) {
      const detail = err.response?.data?.detail;
      setError(Array.isArray(detail) ? detail.map((item) => item.message || item).join(', ') : detail || err.message);
    } finally {
      setUploading(false);
    }
  }

  return (
    <div className="projects-app">
      <aside className="projects-sidebar">
        <Link className="projects-brand" to="/projects">Driftwatch</Link>
        <p className="sidebar-caption">WORKSPACE</p>
        <nav className="sidebar-nav">
          <Link className="nav-item active" to="/projects">Projects</Link>
          <Link className="nav-item" to={`/projects/${projectId}`}>Monitoring</Link>
        </nav>
      </aside>

      <main className="projects-main">
        <header className="projects-topbar">
          <div className="breadcrumbs">
            <Link to="/projects">Projects</Link>
            <span>/</span>
            <Link to={`/projects/${projectId}`}>Project overview</Link>
            <span>/</span>
            <strong>Upload data</strong>
          </div>
        </header>

        <section className="projects-content upload-content">
          <p className="page-kicker">PRODUCTION DATA</p>
          <h1>Upload a batch</h1>
          <p className="page-description">Upload a CSV to validate and summarize it for monitoring.</p>

          <form className="upload-card" onSubmit={submitUpload}>
            <label className="batch-dropzone" htmlFor="batch-file">
              <input
                id="batch-file"
                type="file"
                accept=".csv,text/csv"
                onChange={(event) => {
                  const selected = event.target.files[0];
                  setFile(selected?.name.toLowerCase().endsWith('.csv') ? selected : null);
                  setError(selected && !selected.name.toLowerCase().endsWith('.csv')
                    ? 'Choose a CSV file.'
                    : '');
                }}
              />
              <strong>{file ? file.name : 'Choose or drop a CSV file'}</strong>
              <span>CSV format · Must match the confirmed project schema</span>
            </label>

            <label className="upload-field" htmlFor="window-size">
              Window size
              <select id="window-size" value={windowSize} onChange={(event) => setWindowSize(event.target.value)}>
                <option value="">Use project default</option>
                <option value="day">Day</option>
                <option value="week">Week</option>
                <option value="batch">Batch</option>
              </select>
            </label>

            {error && <p className="upload-error" role="alert">{error}</p>}
            {result && (
              <div className="upload-success" role="status">
                <strong>{result.duplicate ? 'This file was already uploaded.' : 'Batch uploaded.'}</strong>
                <span>{result.n_rows ?? 0} rows · {result.windows?.length ?? 0} windows</span>
              </div>
            )}

            <footer className="upload-actions">
              <Link className="back-button" to={`/projects/${projectId}`}>Cancel</Link>
              <button className="new-project-button" type="submit" disabled={uploading}>
                {uploading ? 'Uploading…' : 'Upload batch'}
              </button>
            </footer>
          </form>
        </section>
      </main>
    </div>
  );
}

export default BatchUpload;
import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import axios from 'axios';

function MonitoringHome() {
  const [projects, setProjects] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    async function loadProjects() {
      const token = localStorage.getItem('access_token');

      try {
        const response = await axios.get(
          'http://127.0.0.1:8000/api/v1/projects',
          { headers: { Authorization: `Bearer ${token}` } }
        );
        setProjects(response.data);
      } catch (err) {
        setError(err.response?.data?.detail || 'Could not load projects.');
      } finally {
        setLoading(false);
      }
    }

    loadProjects();
  }, []);

  if (loading) return <p>Loading projects…</p>;
  if (error) return <p role="alert">{error}</p>;

  if (projects.length === 0) {
    return (
      <section>
        <h1>Monitoring</h1>
        <p>Create a project first to start monitoring a model.</p>
        <Link to="/projects/new">Create project</Link>
      </section>
    );
  }

  return (
    <section>
      <h1>Choose a project to monitor</h1>
      <div className="monitoring-project-grid">
        {projects.map((project) => (
          <Link
            className="monitoring-project-card"
            key={project.id}
            to={`/projects/${project.id}`}
          >
            <h2>{project.name}</h2>
            <p>{project.task_type}</p>
            <span>{project.status.replace('_', ' ')}</span>
          </Link>
        ))}
      </div>
    </section>
  );
}

export default MonitoringHome;
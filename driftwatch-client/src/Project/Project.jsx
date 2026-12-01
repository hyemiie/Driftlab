import React, { useMemo, useState, useEffect } from 'react';
import './project.css';
import axios from 'axios';


// const projectList = [
//   {
//     id: 'customer-churn',
//     name: 'Customer churn model',
//     description: 'Subscription retention predictions',
//     status: 'Healthy',
//     model: 'XGBoost · Classification',
//     features: 18,
//     latestWindow: 'Today, 10:42 AM',
//     driftedFeatures: 0,
//     initial: 'C',
//     color: 'mint',
//   },
//   {
//     id: 'titanic-survival',
//     name: 'Passenger survival model',
//     description: 'Passenger data · Reference and weekly batches',
//     status: 'Warning',
//     model: 'Logistic regression · Classification',
//     features: 7,
//     latestWindow: 'Today, 9:18 AM',
//     driftedFeatures: 2,
//     initial: 'P',
//     color: 'blue',
//   },
//   {
//     id: 'house-prices',
//     name: 'House price estimator',
//     description: 'Residential property value predictions',
//     status: 'Degraded',
//     model: 'Random forest · Regression',
//     features: 12,
//     latestWindow: 'Yesterday, 4:06 PM',
//     driftedFeatures: 4,
//     initial: 'H',
//     color: 'peach',
//   },
// ];

function Icon({ name, size = 20 }) {
  const base = {
    width: size,
    height: size,
    viewBox: '0 0 24 24',
    fill: 'none',
    stroke: 'currentColor',
    strokeWidth: 1.8,
    strokeLinecap: 'round',
    strokeLinejoin: 'round',
    'aria-hidden': true,
  };

  const paths = {
    leaf: <><path d="M20.5 3.5C12 3.5 5 5.2 3.2 11.1c-1 3.3 1.2 6.4 4.5 6.4 6.4 0 10.5-6.7 12.8-14Z" /><path d="M3.5 20.5c3.1-5.1 7.5-8.5 13.1-10.8" /></>,
    grid: <><rect x="3" y="3" width="8" height="8" rx="2" /><rect x="13" y="3" width="8" height="5" rx="2" /><rect x="13" y="10" width="8" height="11" rx="2" /><rect x="3" y="13" width="8" height="8" rx="2" /></>,
    chart: <><path d="M3 19V5M3 19h18" /><path d="m6 15 4-4 3 2 6-7" /><path d="M16 6h3v3" /></>,
    bell: <><path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9" /><path d="M10 21h4" /></>,
    settings: <><circle cx="12" cy="12" r="3" /><path d="m19.4 15 .1.1 1.4 1.1-1.4 2.4-1.7-.6a8 8 0 0 1-1.6.9l-.3 1.8h-2.8l-.3-1.8a8 8 0 0 1-1.6-.9l-1.7.6-1.4-2.4 1.4-1.1a7 7 0 0 1 0-1.9l-1.4-1.1 1.4-2.4 1.7.6a8 8 0 0 1 1.6-.9l.3-1.8h2.8l.3 1.8a8 8 0 0 1 1.6.9l1.7-.6 1.4 2.4-1.4 1.1a7 7 0 0 1-.1 1.8Z" transform="translate(-1 -1)" /></>,
    search: <><circle cx="10.8" cy="10.8" r="6.8" /><path d="m16 16 5 5" /></>,
    plus: <><path d="M12 5v14M5 12h14" /></>,
    arrow: <><path d="M5 12h14M13 6l6 6-6 6" /></>,
    moon: <path d="M20.5 14.2A8.5 8.5 0 0 1 9.8 3.5 8.5 8.5 0 1 0 20.5 14.2Z" />,
    sun: <><circle cx="12" cy="12" r="4" /><path d="M12 2v2m0 16v2M4.9 4.9l1.4 1.4m11.4 11.4 1.4 1.4M2 12h2m16 0h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" /></>,
    dots: <><circle cx="5" cy="12" r="1" /><circle cx="12" cy="12" r="1" /><circle cx="19" cy="12" r="1" /></>,
  };

  return <svg {...base}>{paths[name]}</svg>;
}

function Projects() {
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('All statuses');
  const [isDark, setIsDark] = useState(false);
  const [projectList, setProjectList] = useState([]);
  const [projectCount, setProjectCount] = useState(0);
  
const projects = useMemo(() => {
  const query = search.trim().toLowerCase();

  return projectList.filter((project) => {
    const searchableText = [
      project.name,
      project.task_type,
      project.status,
    ]
      .filter(Boolean)
      .join(' ')
      .toLowerCase();

    const matchesSearch = searchableText.includes(query);
    const matchesStatus =
      statusFilter === 'All statuses' || project.status === statusFilter;

    return matchesSearch && matchesStatus;
  });
}, [projectList, search, statusFilter]);

  
useEffect(() => {
    async function getProjectList() {
      const token = localStorage.getItem('access_token');

      if (!token) {
        console.error('No access token found. Please sign in.');
        return;
      }

      try {
        const response = await axios.get(
          'http://127.0.0.1:8000/projects',
          {
            headers: {
              Authorization: `Bearer ${token}`,
            },
          }
        );

        setProjectList(response.data);
        console.log('length', response.data.length)
        setProjectCount(response.data.length)
        
        console.log('Project response:', response.data);
      } catch (error) {
        console.error(
          'Could not load projects:',
          error.response?.data || error.message
        );
      }
    }

    getProjectList();
  }, []);



  return (
    <div className={`projects-app${isDark ? ' is-dark' : ''}`}>
      <aside className="projects-sidebar">
        <a className="projects-brand" href="/" aria-label="Driftwatch home">
          <span className="projects-brand-icon"><Icon name="leaf" size={24} /></span>
          <span>Driftwatch</span>
        </a>

        <p className="sidebar-caption">WORKSPACE</p>
        <nav className="sidebar-nav" aria-label="Main navigation">
          <a className="nav-item active" href="/projects"><Icon name="grid" />Projects</a>
          {/* <a className="nav-item" href="/monitoring"><Icon name="chart" />Monitoring</a> */}
          <a className="nav-item" href="/alerts"><Icon name="bell" />Alerts<span className="nav-count">2</span></a>
        </nav>

        <div className="sidebar-bottom">
          <a className="nav-item" href="/settings"><Icon name="settings" />Settings</a>
          <div className="profile-mini">
            <span className="profile-avatar">JD</span>
            <span className="profile-info"><strong>Jane Doe</strong><small>Workspace owner</small></span>
            <button className="icon-button profile-menu" type="button" aria-label="Open profile menu"><Icon name="dots" /></button>
          </div>
        </div>
      </aside>

      <main className="projects-main">
        <header className="projects-topbar">
          <div className="breadcrumbs"><span>Workspace</span><span className="crumb-slash">/</span><strong>Projects</strong></div>
          <button
            className="icon-button theme-button"
            type="button"
            onClick={() => setIsDark((current) => !current)}
            aria-label={`Switch to ${isDark ? 'light' : 'dark'} mode`}
            title={`Switch to ${isDark ? 'light' : 'dark'} mode`}
          >
            <Icon name={isDark ? 'sun' : 'moon'} size={19} />
          </button>
        </header>

        <section className="projects-content">
          <div className="page-heading">
            <div>
              <p className="page-kicker">MODEL WORKSPACE</p>
              <h1>Your projects</h1>
              <p className="page-description">Keep an eye on the data and performance behind every model.</p>
            </div>
            <a className="new-project-button" href="/projects/new"><Icon name="plus" size={19} />New project</a>
          </div>

          <div className="overview-cards" aria-label="Project overview">
            <article className="overview-card">
              <span className="overview-label">Total projects</span>
              <strong>{projectCount}</strong>
              <span className="overview-note">Across this workspace</span>
            </article>
            <article className="overview-card">
              <span className="overview-label">Healthy</span>
              <strong className="metric-green">01</strong>
              <span className="overview-note">No active drift detected</span>
            </article>
            <article className="overview-card">
              <span className="overview-label">Needs attention</span>
              <strong className="metric-amber">02</strong>
              <span className="overview-note">Review recent changes</span>
            </article>
          </div>

          <div className="list-heading-row">
            <div>
              <h2>All projects <span className="project-total">{projects.length}</span></h2>
              <p>Reference profiles and recent production windows</p>
            </div>
          </div>

          <div className="project-controls">
            <label className="search-box">
              <Icon name="search" size={19} />
              <input
                type="search"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="Search projects"
                aria-label="Search projects"
              />
            </label>
            <label className="filter-label">
              <span className="sr-only">Filter by status</span>
              <select value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)}>
                <option>All statuses</option>
                <option>Healthy</option>
                <option>Warning</option>
                <option>Degraded</option>
              </select>
            </label>
          </div>

          <div className="project-list">
            {projects.map((project) => (
              <article className="project-card" key={project.id}>
                <div className={`project-avatar ${project.color}`}>{project.initial}</div>
                <div className="project-main-info">
                  <a className="project-name" href={`/projects/${project.id}`}>{project.name}</a>
                  <p>{project.description}</p>
                  <span className="project-model">{project.model}</span>
                </div>
                <div className="project-details">
                  <span className={`status-pill ${project.status.toLowerCase()}`}><i />{project.status}</span>
                  <span className="detail-primary">{project.features} features</span>
                  <span className="detail-secondary">{project.driftedFeatures} drifted</span>
                </div>
                <div className="project-updated">
                  <span>Latest window</span>
                  <strong>{project.latestWindow}</strong>
                </div>
                <a className="open-project" href={`/projects/${project.id}`} aria-label={`Open ${project.name}`}>
                  <Icon name="arrow" size={19} />
                </a>
              </article>
            ))}
            {projects.length === 0 && (
              <div className="empty-projects">
                <span className="empty-icon"><Icon name="search" size={22} /></span>
                <strong>No matching projects</strong>
                <p>Try another search or choose a different status.</p>
              </div>
            )}
          </div>

          <p className="data-note">Showing sample project data. Connect this list to your projects API to load your workspace.</p>
        </section>
      </main>
    </div>
  );
}

export default Projects;

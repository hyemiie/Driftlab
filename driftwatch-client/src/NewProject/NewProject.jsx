import React, { useState } from 'react';
import '../Project/project.css';
import './newProject.css';
import axios from 'axios';

const steps = ['Project details', 'Reference data', 'Review schema'];
const columnRoles = ['Feature', 'Target', 'Time', 'Identifier', 'Ignore'];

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
    settings: <><circle cx="12" cy="12" r="3" /><path d="M19 13.5a7.5 7.5 0 0 0 0-3l2-1.5-2-3.5-2.4 1a7.5 7.5 0 0 0-2.6-1L13.5 3h-4L9 5.5a7.5 7.5 0 0 0-2.6 1L4 5.5 2 9l2 1.5a7.5 7.5 0 0 0 0 3L2 15l2 3.5 2.4-1a7.5 7.5 0 0 0 2.6 1l.5 2.5h4l.5-2.5a7.5 7.5 0 0 0 2.6-1l2.4 1 2-3.5-2-1.5Z" transform="translate(0 -1) scale(.96)" /></>,
    plus: <><path d="M12 5v14M5 12h14" /></>,
    moon: <path d="M20.5 14.2A8.5 8.5 0 0 1 9.8 3.5 8.5 8.5 0 1 0 20.5 14.2Z" />,
    sun: <><circle cx="12" cy="12" r="4" /><path d="M12 2v2m0 16v2M4.9 4.9l1.4 1.4m11.4 11.4 1.4 1.4M2 12h2m16 0h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" /></>,
    upload: <><path d="M12 16V4m0 0L7.5 8.5M12 4l4.5 4.5" /><path d="M4 14v5a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-5" /></>,
    file: <><path d="M13 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V10Z" /><path d="M13 3v7h7M8 14h8M8 17h8" /></>,
    back: <><path d="M19 12H5m7 7-7-7 7-7" /></>,
    check: <path d="m5 12 4 4L19 6" />,
    close: <><path d="m18 6-12 12M6 6l12 12" /></>,
  };
  return <svg {...base}>{paths[name]}</svg>;
}

function parseCsvHeader(text) {
  const firstLine = text.replace(/^\uFEFF/, '').split(/\r?\n/, 1)[0] || '';
  const values = [];
  let value = '';
  let insideQuotes = false;

  for (let index = 0; index < firstLine.length; index += 1) {
    const character = firstLine[index];
    if (character === '"' && firstLine[index + 1] === '"' && insideQuotes) {
      value += '"';
      index += 1;
    } else if (character === '"') {
      insideQuotes = !insideQuotes;
    } else if (character === ',' && !insideQuotes) {
      values.push(value.trim());
      value = '';
    } else {
      value += character;
    }
  }
  values.push(value.trim());
  return values.filter(Boolean);
}


const API_URL = 'http://127.0.0.1:8000';

async function createProject({ name, taskType, file, columns }) {
  const token = localStorage.getItem('access_token'); // Use your app's token key
  if (!token) throw new Error('Please sign in before creating a project.');

  const config = {
    headers: { Authorization: `Bearer ${token}` },
  };

  // 1. Create the project. The API expects JSON with name and task_type.
  const { data: project } = await axios.post(
    `${API_URL}/projects`,
    { name: name.trim(), task_type: taskType.toLowerCase() },
    config
  );

  // 2. Upload the reference CSV. This returns inferred column types.
  const formData = new FormData();
  formData.append('file', file);

  const { data: proposals } = await axios.post(
    `${API_URL}/api/v1/projects/${project.id}/reference`,
    formData,
    config
  );

  // The API requires exactly one target column.
  if (columns.filter((column) => column.role === 'Target').length !== 1) {
    throw new Error('Choose exactly one Target column in the schema review.');
  }

  // 3. Save the selected column roles and types.
  const selectedRoles = new Map(columns.map((column) => [column.name, column.role]));

  const confirmedColumns = proposals.map((proposal) => {
    const selectedRole = selectedRoles.get(proposal.name) || 'Feature';

    const roleMap = {
      Feature: 'feature',
      Target: 'target',
      Time: 'time',
      Identifier: 'id',
      Ignore: 'feature',
    };

    let dtype = proposal.dtype;
    if (selectedRole === 'Target') {
      dtype = taskType === 'Regression' ? 'numeric' : 'categorical';
    } else if (selectedRole === 'Time') {
      dtype = 'datetime';
    } else if (selectedRole === 'Identifier') {
      dtype = 'id';
    } else if (selectedRole === 'Ignore') {
      dtype = 'ignore';
    }

    return {
      name: proposal.name,
      dtype,
      role: roleMap[selectedRole],
    };
  });

  await axios.put(
    `${API_URL}/api/v1/projects/${project.id}/schema`,
    { columns: confirmedColumns },
    config
  );

  // 4. Calculate and store the reference profile.
  await axios.post(
    `${API_URL}/api/v1/projects/${project.id}/profile`,
    {},
    config
  );

  return project;
}

// export default function NewProjectPage() {
//   return <NewProject onCreateProject={createProject} />;
// }


function NewProject({ onCreateProject }) {
  const [step, setStep] = useState(0);
  const [isDark, setIsDark] = useState(false);
  const [project, setProject] = useState({ name: '', description: '', taskType: 'Classification' });
  const [file, setFile] = useState(null);
  const [columns, setColumns] = useState([]);
  const [error, setError] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [dragging, setDragging] = useState(false);

  function updateProject(event) {
    setProject((current) => ({ ...current, [event.target.name]: event.target.value }));
  }

  async function selectFile(selectedFile) {
    setError('');
    if (!selectedFile) return;
    if (!selectedFile.name.toLowerCase().endsWith('.csv')) {
      setError('Please choose a CSV file.');
      return;
    }
    try {
      const text = await selectedFile.text();
      const header = parseCsvHeader(text);
      if (!header.length) {
        setError('This CSV does not appear to have a header row.');
        return;
      }
      setFile(selectedFile);
      setColumns(header.map((name) => ({ name, role: 'Feature' })));
      setStep(2);
    } catch {
      setError('Could not read this file. Please choose another CSV.');
    }
  }

  function updateColumnRole(columnName, role) {
    setColumns((current) => current.map((column) => (
      column.name === columnName ? { ...column, role } : column
    )));
  }

  function nextStep() {
    setError('');
    if (step === 0 && !project.name.trim()) {
      setError('Enter a project name to continue.');
      return;
    }
    if (step === 1 && !file) {
      setError('Upload a reference CSV to continue.');
      return;
    }
    if (step < steps.length - 1) setStep((current) => current + 1);
  }

  async function submitProject(event) {
    event.preventDefault();
    if (!file) {
      setStep(1);
      setError('Upload a reference CSV before creating the project.');
      return;
    }
    const payload = {
      ...project,
      file,
      columns,
    };
    if (!onCreateProject) {
      setError('The form is ready. Connect the onCreateProject prop to your API to save it.');
      return;
    }
    setIsSubmitting(true);
    setError('');
    try {
      await onCreateProject(payload);
    } catch (submitError) {
      setError(submitError?.message || 'Could not create the project. Please try again.');
    } finally {
      setIsSubmitting(false);
    }
  }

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
          <a className="nav-item" href="/monitoring"><Icon name="chart" />Monitoring</a>
          <a className="nav-item" href="/alerts"><Icon name="bell" />Alerts</a>
        </nav>
        <div className="sidebar-bottom">
          <a className="nav-item" href="/settings"><Icon name="settings" />Settings</a>
          <div className="profile-mini">
            <span className="profile-avatar">JD</span>
            <span className="profile-info"><strong>Jane Doe</strong><small>Workspace owner</small></span>
          </div>
        </div>
      </aside>

      <main className="projects-main">
        <header className="projects-topbar">
          <div className="breadcrumbs"><a href="/projects">Projects</a><span className="crumb-slash">/</span><strong>New project</strong></div>
          <button
            className="icon-button theme-button"
            type="button"
            onClick={() => setIsDark((current) => !current)}
            aria-label={`Switch to ${isDark ? 'light' : 'dark'} mode`}
          >
            <Icon name={isDark ? 'sun' : 'moon'} size={19} />
          </button>
        </header>

        <section className="projects-content new-project-content">
          <div className="new-project-heading">
            <div>
              <p className="page-kicker">PROJECT SETUP</p>
              <h1>Create a project</h1>
              <p className="page-description">Start with a reference dataset. You can connect production data after setup.</p>
            </div>
            <a className="cancel-link" href="/projects">Cancel</a>
          </div>

          <div className="setup-stepper" aria-label="Project setup steps">
            {steps.map((label, index) => (
              <div className={`setup-step${index === step ? ' current' : ''}${index < step ? ' complete' : ''}`} key={label}>
                <span className="step-marker">{index < step ? <Icon name="check" size={15} /> : index + 1}</span>
                <span className="step-label">{label}</span>
              </div>
            ))}
          </div>

          <form className="setup-card" onSubmit={submitProject}>
            {step === 0 && (
              <section className="setup-panel">
                <div className="setup-panel-heading">
                  <span className="panel-icon"><Icon name="grid" /></span>
                  <div><h2>Project details</h2><p>Give this model a name and choose the kind of predictions it makes.</p></div>
                </div>

                <div className="setup-fields">
                  <label className="setup-field full-field" htmlFor="project-name">
                    <span>Project name <b>*</b></span>
                    <input id="project-name" name="name" value={project.name} onChange={updateProject} placeholder="e.g. Customer churn model" required maxLength={100} />
                  </label>
                  <label className="setup-field full-field" htmlFor="project-description">
                    <span>Description <small>Optional</small></span>
                    <textarea id="project-description" name="description" value={project.description} onChange={updateProject} placeholder="What does this model monitor?" rows={3} maxLength={500} />
                  </label>
                  <label className="setup-field full-field" htmlFor="task-type">
                    <span>Prediction type</span>
                    <select id="task-type" name="taskType" value={project.taskType} onChange={updateProject}>
                      <option>Classification</option>
                      <option>Regression</option>
                    </select>
                    <small className="field-hint">You can configure prediction and performance tracking later.</small>
                  </label>
                </div>
              </section>
            )}

            {step === 1 && (
              <section className="setup-panel">
                <div className="setup-panel-heading">
                  <span className="panel-icon"><Icon name="upload" /></span>
                  <div><h2>Upload reference data</h2><p>Use the baseline data that represents normal model inputs.</p></div>
                </div>

                <label
                  className={`csv-dropzone${dragging ? ' dragging' : ''}`}
                  htmlFor="reference-csv"
                  onDragOver={(event) => { event.preventDefault(); setDragging(true); }}
                  onDragLeave={() => setDragging(false)}
                  onDrop={(event) => { event.preventDefault(); setDragging(false); selectFile(event.dataTransfer.files[0]); }}
                >
                  <input id="reference-csv" type="file" accept=".csv,text/csv" onChange={(event) => selectFile(event.target.files[0])} />
                  <span className="upload-symbol"><Icon name="upload" size={24} /></span>
                  <strong>Drop your reference CSV here</strong>
                  <span>or <em>browse files</em> on your computer</span>
                  <small>CSV format · Include a header row</small>
                </label>

                <div className="privacy-note"><Icon name="file" size={17} /><span>Your reference data is used to establish the baseline distributions for drift checks.</span></div>
              </section>
            )}

            {step === 2 && (
              <section className="setup-panel">
                <div className="setup-panel-heading">
                  <span className="panel-icon"><Icon name="check" /></span>
                  <div><h2>Review your schema</h2><p>Confirm how each CSV column should be used in monitoring.</p></div>
                </div>

                <div className="file-summary">
                  <span className="file-summary-icon"><Icon name="file" /></span>
                  <span className="file-summary-text"><strong>{file?.name}</strong><small>{file ? `${(file.size / 1024).toFixed(1)} KB` : ''} · {columns.length} columns detected</small></span>
                  <button className="remove-file" type="button" onClick={() => { setFile(null); setColumns([]); setStep(1); }} aria-label="Remove selected file"><Icon name="close" size={18} /></button>
                </div>

                <div className="schema-table-wrap">
                  <div className="schema-table-head"><span>Column name</span><span>Role</span></div>
                  {columns.map((column) => (
                    <div className="schema-row" key={column.name}>
                      <span className="schema-column-name"><Icon name="file" size={16} />{column.name}</span>
                      <label className="schema-role-label">
                        <span className="sr-only">Role for {column.name}</span>
                        <select value={column.role} onChange={(event) => updateColumnRole(column.name, event.target.value)}>
                          {columnRoles.map((role) => <option key={role}>{role}</option>)}
                        </select>
                      </label>
                    </div>
                  ))}
                </div>
                <p className="schema-hint">Columns marked as <strong>Feature</strong> will be included in distribution drift checks.</p>
              </section>
            )}

            {error && <p className="setup-error" role="alert">{error}</p>}

            <footer className="setup-actions">
              <button className="back-button" type="button" onClick={() => { setError(''); setStep((current) => Math.max(0, current - 1)); }} disabled={step === 0}>
                <Icon name="back" size={17} />Back
              </button>
              {step < steps.length - 1 ? (
                <button className="new-project-button" type="button" onClick={nextStep}>
                  Continue<Icon name="plus" size={17} />
                </button>
              ) : (
                <button className="new-project-button" type="submit" disabled={isSubmitting}>
                  {isSubmitting ? 'Creating…' : 'Create project'}<Icon name="check" size={17} />
                </button>
              )}
            </footer>
          </form>
          <p className="setup-footer-note">You can update project settings and add production data after creation.</p>
        </section>
      </main>
    </div>
  );
}

function NewProjectPage() {
  return <NewProject onCreateProject={createProject} />;
}

export default NewProjectPage;
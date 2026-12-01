import React from 'react';
import { BrowserRouter, Routes, Route } from 'react-router-dom';

import Login from './Login/Login';
import Project from './Project/Project';
// import NewProject from './NewProject/NewProject';
import NewProjectPage from './NewProject/NewProject';
import ProjectDashboard from './Project/ProjectDashboard';
import BatchUpload from './Project/BatchUpload';
import MonitoringHome from './Project/Monitoring';
import Signup from './Login/Signup';

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Login />} />
        <Route path="/login" element={<Login />} />
        <Route path="/signup" element={<Signup />} />
        <Route path="/dashboard" element={<Project />} />
        <Route path="/projects/new" element={<NewProjectPage />} />
        <Route path="/projects/:projectId" element={<ProjectDashboard />} />
        <Route path="/projects/:projectId/upload" element={<BatchUpload />} />
        <Route path="/monitoring" element={<MonitoringHome />} />
      </Routes>
    </BrowserRouter>
  );
}

export default App;
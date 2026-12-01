import React, { useState } from 'react';
import './login.css';
import { useNavigate } from 'react-router-dom';

import axios from 'axios';
import Projects from '../Project/Project';

function Icon({ name, size = 20, className = '' }) {
  const common = {
    className,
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
    mail: <><rect x="3" y="5" width="18" height="14" rx="2" /><path d="m4 7 8 6 8-6" /></>,
    lock: <><rect x="4" y="10" width="16" height="11" rx="2" /><path d="M8 10V7a4 4 0 0 1 8 0v3M12 14v3" /></>,
    eye: <><path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12Z" /><circle cx="12" cy="12" r="3" /></>,
    eyeOff: <><path d="m3 3 18 18M10.6 10.6a2 2 0 0 0 2.8 2.8" /><path d="M9.9 5.2A10.8 10.8 0 0 1 12 5c6.5 0 10 7 10 7a15 15 0 0 1-3.2 4.1M6.2 6.2C3.4 8 2 12 2 12s3.5 7 10 7c1 0 1.9-.2 2.8-.5" /></>,
    database: <><ellipse cx="12" cy="5" rx="8" ry="3" /><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3" /></>,
    chart: <><path d="M3 19V5M3 19h18" /><path d="m6 15 4-4 3 2 6-7" /><path d="M16 6h3v3" /></>,
    shield: <><path d="M12 22s8-4 8-11V5l-8-3-8 3v6c0 7 8 11 8 11Z" /><path d="m9 12 2 2 4-4" /></>,
    sun: <><circle cx="12" cy="12" r="4" /><path d="M12 2v2m0 16v2M4.9 4.9l1.4 1.4m11.4 11.4 1.4 1.4M2 12h2m16 0h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" /></>,
    moon: <path d="M20.5 14.2A8.5 8.5 0 0 1 9.8 3.5 8.5 8.5 0 1 0 20.5 14.2Z" />,
  };

  return <svg {...common}>{paths[name]}</svg>;
}

function Login() {
  const [showPassword, setShowPassword] = useState(false);
  const [password, setPassword] = useState(null);
  const [email, setEmail] = useState(null);
  const [isDark, setIsDark] = useState(false);
  const [isLoggedIn, setIsLoggedIn] = useState(false);
  const navigate = useNavigate();

const handleSubmit = async (e) => {
  e.preventDefault();

  try {
    const response = await axios.post(
      'http://127.0.0.1:8000/api/v1/auth/login',
      new URLSearchParams({
        username: email,
        password: password
      })
    );

    console.log("Login response:", response.data);
    console.log("Login successful, navigating...");

    localStorage.setItem(
      'access_token',
      response.data.access_token
    );

    navigate('/dashboard');

  } catch (error) {
    console.log("Login error:", error.response?.data || error.message);
  }
};

  return (
    <main className={`login-page${isDark ? ' is-dark' : ''}`}>
      <header className="login-header">
        <a className="brand" href="/" aria-label="Driftwatch home">
          <span className="brand-mark"><Icon name="leaf" size={25} /></span>
          <span>Driftwatch</span>
        </a>
        <button
          className="theme-toggle"
          type="button"
          onClick={() => setIsDark((current) => !current)}
          aria-label={`Switch to ${isDark ? 'light' : 'dark'} mode`}
          title={`Switch to ${isDark ? 'light' : 'dark'} mode`}
        >
          <Icon name={isDark ? 'sun' : 'moon'} size={18} />
        </button>
      </header>
      {isLoggedIn ? <Projects/> : 

      <div className="login-layout">
        <section className="login-intro" aria-label="About Driftwatch">
          <span className="intro-spark" aria-hidden="true">✳</span>
          <p className="eyebrow">MODEL HEALTH, MADE CLEAR</p>
          <h1>Monitor your models with confidence.</h1>
          <p className="intro-copy">
            Track data drift, performance, and model health in one place.
          </p>

          <ul className="feature-list">
            <li>
              <span className="feature-icon"><Icon name="database" /></span>
              <span>Reference-based<br />drift checks</span>
            </li>
            <li>
              <span className="feature-icon"><Icon name="chart" /></span>
              <span>Performance with<br />delayed labels</span>
            </li>
            <li>
              <span className="feature-icon"><Icon name="shield" /></span>
              <span>Clear health<br />recommendations</span>
            </li>
          </ul>
        </section>

        <section className="login-form-wrap" aria-label="Sign in">
          <form className="login-card" onSubmit={handleSubmit}>
            <div className="card-heading">
              <h2>Welcome back</h2>
              <p>Sign in to your workspace</p>
            </div>

            <label className="field-label" htmlFor="login-email">Email address</label>
            <div className="input-wrap">
              <Icon name="mail" className="input-icon" />
              <input
                id="login-email"
                name="email"
                type="email"
                placeholder="you@company.com"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </div>

            <label className="field-label" htmlFor="login-password">Password</label>
            <div className="input-wrap">
              <Icon name="lock" className="input-icon" />
              <input
                id="login-password"
                name="password"
                type={showPassword ? 'text' : 'password'}
                placeholder="Enter your password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
              <button
                className="password-toggle"
                type="button"
                onClick={() => setShowPassword((current) => !current)}
                aria-label={showPassword ? 'Hide password' : 'Show password'}
              >
                <Icon name={showPassword ? 'eyeOff' : 'eye'} size={19} />
              </button>
            </div>

            <div className="form-options">
              <label className="remember-option" htmlFor="remember-me">
                <input id="remember-me" name="remember" type="checkbox" />
                <span>Remember me</span>
              </label>
              <a className="text-link" href="/forgot-password">Forgot password?</a>
            </div>

            <button className="sign-in-button" type="submit">Sign in</button>

            <div className="form-divider"><span>or</span></div>
            <p className="signup-prompt">
              New to Driftwatch? <a className="text-link" href="/signup">Create an account</a>
            </p>

            <p className="secure-note">
              <Icon name="lock" size={16} />
              <span>Your session is secure and encrypted.</span>
            </p>
          </form>
        </section>
      </div>
      }
    </main>
    );
}

export default Login;

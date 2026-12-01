import React, { useState } from 'react';
import axios from 'axios';
import './Signup.css';

const API_URL = 'http://127.0.0.1:8000/api/v1';

function Icon({ name, size = 20, className = '' }) {
  const paths = {
    leaf: <>
      <path d="M20.5 3.5C12 3.5 5 5.2 3.2 11.1c-1 3.3 1.2 6.4 4.5 6.4 6.4 0 10.5-6.7 12.8-14Z" />
      <path d="M3.5 20.5c3.1-5.1 7.5-8.5 13.1-10.8" />
    </>,
    mail: <>
      <rect x="3" y="5" width="18" height="14" rx="2" />
      <path d="m4 7 8 6 8-6" />
    </>,
    lock: <>
      <rect x="4" y="10" width="16" height="11" rx="2" />
      <path d="M8 10V7a4 4 0 0 1 8 0v3M12 14v3" />
    </>,
    eye: <>
      <path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12Z" />
      <circle cx="12" cy="12" r="3" />
    </>,
    eyeOff: <>
      <path d="m3 3 18 18M10.6 10.6a2 2 0 0 0 2.8 2.8" />
      <path d="M9.9 5.2A10.8 10.8 0 0 1 12 5c6.5 0 10 7 10 7a15 15 0 0 1-3.2 4.1M6.2 6.2C3.4 8 2 12 2 12s3.5 7 10 7c1 0 1.9-.2 2.8-.5" />
    </>,
    sun: <>
      <circle cx="12" cy="12" r="4" />
      <path d="M12 2v2m0 16v2M4.9 4.9l1.4 1.4m11.4 11.4 1.4 1.4M2 12h2m16 0h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
    </>,
    moon: <path d="M20.5 14.2A8.5 8.5 0 0 1 9.8 3.5 8.5 8.5 0 1 0 20.5 14.2Z" />,
    check: <path d="m5 12 4 4L19 6" />,
  };

  return (
    <svg
      className={className}
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {paths[name]}
    </svg>
  );
}

export default function Signup() {
  const [isDark, setIsDark] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [error, setError] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [created, setCreated] = useState(false);

  async function handleSubmit(event) {
    event.preventDefault();
    setError('');

    if (password !== confirmPassword) {
      setError('The passwords do not match.');
      return;
    }

    if (password.length < 8) {
      setError('Your password must be at least 8 characters.');
      return;
    }

    setIsSubmitting(true);

    try {
      await axios.post(`${API_URL}/auth/signup`, {
        email: email.trim(),
        password,
      });

      // Signup returns the created user, not a JWT.
      setCreated(true);
    } catch (requestError) {
      const detail = requestError.response?.data?.detail;
      setError(
        typeof detail === 'string'
          ? detail
          : 'Could not create your account. Please try again.'
      );
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <main className={`signup-page${isDark ? ' is-dark' : ''}`}>
      <header className="signup-header">
        <a className="signup-brand" href="/" aria-label="Driftwatch home">
          <span className="signup-brand-mark">
            <Icon name="leaf" size={25} />
          </span>
          <span>Driftwatch</span>
        </a>

        <button
          className="signup-theme-toggle"
          type="button"
          onClick={() => setIsDark((current) => !current)}
          aria-label={`Switch to ${isDark ? 'light' : 'dark'} mode`}
        >
          <Icon name={isDark ? 'sun' : 'moon'} size={18} />
        </button>
      </header>

      <div className="signup-layout">
        <section className="signup-intro" aria-label="About Driftwatch">
          <span className="signup-spark" aria-hidden="true">✳</span>
          <p className="signup-eyebrow">A CLEARER VIEW OF MODEL HEALTH</p>
          <h1>Make every model shift easier to see.</h1>
          <p className="signup-intro-copy">
            Create your workspace to monitor data drift, performance, and model health.
          </p>
          <div className="signup-note">
            <span className="signup-note-icon"><Icon name="check" /></span>
            <span>Start with one account. Add projects whenever you’re ready.</span>
          </div>
        </section>

        <section className="signup-form-wrap" aria-label="Create account">
          <div className="signup-card">
            {created ? (
              <div className="signup-success" role="status">
                <span className="signup-success-icon">
                  <Icon name="check" size={25} />
                </span>
                <h2>Your account is ready</h2>
                <p>
                  You can now sign in with <strong>{email.trim()}</strong>.
                </p>
                <a className="signup-submit" href="/login">
                  Continue to sign in
                </a>
              </div>
            ) : (
              <>
                <div className="signup-card-heading">
                  <p className="signup-card-kicker">GET STARTED</p>
                  <h2>Create your account</h2>
                  <p>Use your email to set up a Driftwatch workspace.</p>
                </div>

                <form onSubmit={handleSubmit} noValidate>
                  <label className="signup-field-label" htmlFor="signup-email">
                    Email address
                  </label>
                  <div className="signup-input-wrap">
                    <Icon name="mail" className="signup-input-icon" />
                    <input
                      id="signup-email"
                      name="email"
                      type="email"
                      autoComplete="email"
                      placeholder="you@company.com"
                      value={email}
                      onChange={(event) => setEmail(event.target.value)}
                      required
                    />
                  </div>

                  <label className="signup-field-label" htmlFor="signup-password">
                    Password
                  </label>
                  <div className="signup-input-wrap">
                    <Icon name="lock" className="signup-input-icon" />
                    <input
                      id="signup-password"
                      name="password"
                      type={showPassword ? 'text' : 'password'}
                      autoComplete="new-password"
                      placeholder="At least 8 characters"
                      minLength={8}
                      value={password}
                      onChange={(event) => setPassword(event.target.value)}
                      required
                    />
                    <button
                      className="signup-password-toggle"
                      type="button"
                      onClick={() => setShowPassword((value) => !value)}
                      aria-label={showPassword ? 'Hide password' : 'Show password'}
                    >
                      <Icon name={showPassword ? 'eyeOff' : 'eye'} size={19} />
                    </button>
                  </div>

                  <label
                    className="signup-field-label"
                    htmlFor="signup-confirm-password"
                  >
                    Confirm password
                  </label>
                  <div className="signup-input-wrap">
                    <Icon name="lock" className="signup-input-icon" />
                    <input
                      id="signup-confirm-password"
                      name="confirmPassword"
                      type={showConfirmPassword ? 'text' : 'password'}
                      autoComplete="new-password"
                      placeholder="Enter your password again"
                      value={confirmPassword}
                      onChange={(event) => setConfirmPassword(event.target.value)}
                      required
                    />
                    <button
                      className="signup-password-toggle"
                      type="button"
                      onClick={() => setShowConfirmPassword((value) => !value)}
                      aria-label={
                        showConfirmPassword ? 'Hide password' : 'Show password'
                      }
                    >
                      <Icon
                        name={showConfirmPassword ? 'eyeOff' : 'eye'}
                        size={19}
                      />
                    </button>
                  </div>

                  {error && (
                    <p className="signup-error" role="alert">{error}</p>
                  )}

                  <button
                    className="signup-submit"
                    type="submit"
                    disabled={isSubmitting}
                  >
                    {isSubmitting ? 'Creating account…' : 'Create account'}
                  </button>
                </form>

                <p className="signup-login-prompt">
                  Already have an account? <a href="/login">Sign in</a>
                </p>
                <p className="signup-secure-note">
                  <Icon name="lock" size={15} />
                  Your account details are sent securely.
                </p>
              </>
            )}
          </div>
        </section>
      </div>
    </main>
  );
}
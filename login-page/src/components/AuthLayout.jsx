import { Eye } from "lucide-react";
import "../styles/Auth.css";

export default function AuthLayout({ children }) {
  return (
    <div className="auth-root">
      <main className="auth-main">
        <header className="auth-brand" aria-label="VisionMate">
          <span className="auth-brand-icon" aria-hidden="true">
            <Eye size={26} strokeWidth={2.2} />
          </span>
          <span className="auth-brand-name">VisionMate</span>
        </header>
        {children}
        <p className="auth-tagline">Accessibility First</p>
      </main>
    </div>
  );
}

export function AuthField({
  id,
  label,
  type,
  name,
  value,
  onChange,
  onBlur,
  autoComplete,
  icon: Icon,
  error,
  toggle,
  required = true,
}) {
  const errorId = `${id}-error`;

  return (
    <div className={`auth-field${error ? " has-error" : ""}`}>
      <label className="auth-label" htmlFor={id}>
        {label}
      </label>
      <div className="auth-input-wrap">
        <Icon className="auth-input-icon" size={18} aria-hidden="true" />
        <input
          className="auth-input"
          id={id}
          name={name}
          type={type}
          value={value}
          onChange={onChange}
          onBlur={onBlur}
          autoComplete={autoComplete}
          required={required}
          aria-invalid={Boolean(error)}
          aria-describedby={error ? errorId : undefined}
          aria-label={label}
        />
        {toggle}
      </div>
      {error && (
        <p className="auth-error" id={errorId} role="alert">
          {error}
        </p>
      )}
    </div>
  );
}

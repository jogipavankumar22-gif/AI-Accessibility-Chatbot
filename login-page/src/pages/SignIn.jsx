import { useState } from "react";
import { Eye, EyeOff, LockKeyhole, Mail } from "lucide-react";
import { Link } from "react-router-dom";
import { AuthField } from "../components/AuthLayout.jsx";

const emailPattern = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

function validate(values) {
  const errors = {};

  if (!values.email.trim()) {
    errors.email = "Email is required.";
  } else if (!emailPattern.test(values.email.trim())) {
    errors.email = "Enter a valid email address.";
  }

  if (!values.password) {
    errors.password = "Password is required.";
  }

  return errors;
}

export default function SignIn() {
  const [values, setValues] = useState({ email: "", password: "" });
  const [errors, setErrors] = useState({});
  const [showPassword, setShowPassword] = useState(false);
  const [hasSubmitted, setHasSubmitted] = useState(false);

  function handleChange(event) {
    const nextValues = { ...values, [event.target.name]: event.target.value };
    setValues(nextValues);
    if (hasSubmitted) setErrors(validate(nextValues));
  }

  function handleSubmit(event) {
    event.preventDefault();
    setHasSubmitted(true);

    const nextErrors = validate(values);
    setErrors(nextErrors);
    if (Object.keys(nextErrors).length > 0) return;

    // Integrate the sign-in API call here. Do not persist credentials in the browser.
  }

  return (
    <section className="auth-card" aria-labelledby="signin-heading">
      <h1 className="auth-heading" id="signin-heading">
        Welcome Back
      </h1>
      <p className="auth-subtitle">Sign in to continue to VisionMate.</p>

      <form className="auth-form" onSubmit={handleSubmit} noValidate>
        <AuthField
          id="signin-email"
          name="email"
          label="Email"
          type="email"
          value={values.email}
          onChange={handleChange}
          autoComplete="email"
          icon={Mail}
          error={errors.email}
        />
        <AuthField
          id="signin-password"
          name="password"
          label="Password"
          type={showPassword ? "text" : "password"}
          value={values.password}
          onChange={handleChange}
          autoComplete="current-password"
          icon={LockKeyhole}
          error={errors.password}
          toggle={
            <button
              className="auth-visibility"
              type="button"
              onClick={() => setShowPassword((visible) => !visible)}
              aria-label={showPassword ? "Hide password" : "Show password"}
              aria-pressed={showPassword}
            >
              {showPassword ? (
                <EyeOff size={19} aria-hidden="true" />
              ) : (
                <Eye size={19} aria-hidden="true" />
              )}
            </button>
          }
        />
        <button className="auth-submit" type="submit">
          Sign In
        </button>
      </form>

      <p className="auth-switch">
        Don&apos;t have an account? <Link to="/signup">Sign Up</Link>
      </p>
    </section>
  );
}

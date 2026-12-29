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
    errors.password = "New password is required.";
  } else if (values.password.length < 8) {
    errors.password = "Password must be at least 8 characters.";
  }

  if (!values.confirmPassword) {
    errors.confirmPassword = "Please confirm your password.";
  } else if (values.password !== values.confirmPassword) {
    errors.confirmPassword = "Passwords do not match.";
  }

  return errors;
}

export default function SignUp() {
  const [values, setValues] = useState({
    email: "",
    password: "",
    confirmPassword: "",
  });
  const [errors, setErrors] = useState({});
  const [visiblePasswords, setVisiblePasswords] = useState({
    password: false,
    confirmPassword: false,
  });
  const [hasSubmitted, setHasSubmitted] = useState(false);

  function handleChange(event) {
    const nextValues = { ...values, [event.target.name]: event.target.value };
    setValues(nextValues);
    if (hasSubmitted) setErrors(validate(nextValues));
  }

  function togglePassword(field) {
    setVisiblePasswords((current) => ({
      ...current,
      [field]: !current[field],
    }));
  }

  function visibilityButton(field, label) {
    const isVisible = visiblePasswords[field];

    return (
      <button
        className="auth-visibility"
        type="button"
        onClick={() => togglePassword(field)}
        aria-label={`${isVisible ? "Hide" : "Show"} ${label.toLowerCase()}`}
        aria-pressed={isVisible}
      >
        {isVisible ? (
          <EyeOff size={19} aria-hidden="true" />
        ) : (
          <Eye size={19} aria-hidden="true" />
        )}
      </button>
    );
  }

  function handleSubmit(event) {
    event.preventDefault();
    setHasSubmitted(true);

    const nextErrors = validate(values);
    setErrors(nextErrors);
    if (Object.keys(nextErrors).length > 0) return;

    // Integrate the sign-up API call here. Do not persist credentials in the browser.
  }

  return (
    <section className="auth-card" aria-labelledby="signup-heading">
      <h1 className="auth-heading" id="signup-heading">
        Create an Account
      </h1>
      <p className="auth-subtitle">Get started with VisionMate.</p>

      <form className="auth-form" onSubmit={handleSubmit} noValidate>
        <AuthField
          id="signup-email"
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
          id="signup-password"
          name="password"
          label="New Password"
          type={visiblePasswords.password ? "text" : "password"}
          value={values.password}
          onChange={handleChange}
          autoComplete="new-password"
          icon={LockKeyhole}
          error={errors.password}
          toggle={visibilityButton("password", "New password")}
        />
        <AuthField
          id="signup-confirm-password"
          name="confirmPassword"
          label="Confirm Password"
          type={visiblePasswords.confirmPassword ? "text" : "password"}
          value={values.confirmPassword}
          onChange={handleChange}
          autoComplete="new-password"
          icon={LockKeyhole}
          error={errors.confirmPassword}
          toggle={visibilityButton("confirmPassword", "Confirm password")}
        />
        <button className="auth-submit" type="submit">
          Sign Up
        </button>
      </form>

      <p className="auth-switch">
        Already have an account? <Link to="/signin">Sign In</Link>
      </p>
    </section>
  );
}

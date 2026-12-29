# VisionMate Authentication Frontend

A responsive, accessible Sign In and Sign Up frontend built with React, Vite, plain CSS, React Router DOM, and Lucide React.

## Requirements

- Node.js 18 or newer
- npm

## Run locally

```bash
npm install
npm run dev
```

Vite prints a local URL (usually `http://localhost:5173`). The root route redirects to `/signin`; `/signup` opens the registration page.

## Production build

```bash
npm run build
npm run preview
```

## Project structure

- `src/components/AuthLayout.jsx` — shared branding, page layout, and accessible field component
- `src/pages/SignIn.jsx` — sign-in form and client-side validation
- `src/pages/SignUp.jsx` — sign-up form and client-side validation
- `src/styles/Auth.css` — styles scoped under `.auth-root`
- `src/App.jsx` — routes and root redirect

## Connect to the authentication API later

Each page has its own `handleSubmit` function. Replace the API integration comment in the relevant handler with the team's API request, passing only the validated values to the API. Handle API errors in that page's state and follow the team's approved session/token strategy. The current forms do not call a backend, simulate successful authentication, log credentials, or store credentials in browser storage.

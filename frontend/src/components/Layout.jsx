import React, { useState } from 'react';
import { NavLink } from 'react-router-dom';
import {
  Camera,
  Eye,
  FileText,
  History,
  Home,
  LayoutDashboard,
  Menu,
  Mic,
  Settings,
  Sparkles,
  X,
  PanelLeftClose,
  PanelLeftOpen,
  LogIn,
  LogOut,
} from 'lucide-react';
import { useAccessibility } from '../context/AccessibilityContext';
import { useAuth } from '../context/AuthContext';
import { ErrorBoundary } from './ErrorBoundary';
import { GlobalAudioNavBar } from './GlobalAudioNavBar';

const NAV_ITEMS = [
  { to: '/', label: 'Home', icon: Home },
  { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/vision', label: 'AI Vision', icon: Camera },
  { to: '/reader', label: 'Doc Reader', icon: FileText },
  { to: '/voice', label: 'Voice Assistant', icon: Mic },
  { to: '/history', label: 'History', icon: History },
  { to: '/settings', label: 'Settings', icon: Settings },
  { to: '/tools', label: 'Extra Tools', icon: Sparkles },
];

const MOBILE_BOTTOM_ITEMS = [
  { to: '/dashboard', label: 'Home', icon: LayoutDashboard },
  { to: '/vision', label: 'Vision', icon: Camera },
  { to: '/reader', label: 'Reader', icon: FileText },
  { to: '/voice', label: 'Voice', icon: Mic },
  { to: '/tools', label: 'Tools', icon: Sparkles },
];

export function Layout({ children }) {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const { preferences } = useAccessibility();
  const { user, logout } = useAuth();

  return (
    <div
      className={`vm-app-shell min-h-screen md:min-h-0 flex flex-col md:flex-row ${
        preferences.high_contrast ? 'bg-black text-white' : 'bg-slate-50 text-slate-900'
      }`}
    >
      {/* Skip to main content for keyboard & screen-reader users */}
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:px-4 focus:py-3 focus:rounded-lg focus:bg-teal-600 focus:text-white focus:font-semibold"
      >
        Skip to main content
      </a>

      {/* Desktop & Tablet Fixed Sidebar */}
      <aside
        aria-label="Primary Navigation"
        className={`vm-sidebar hidden md:flex flex-col shrink-0 bg-[#0F2347] text-white transition-all duration-200 overflow-hidden ${
          sidebarCollapsed ? 'w-20' : 'w-64'
        }`}
      >
        <div
          className={`flex items-center border-b border-white/10 shrink-0 ${
            sidebarCollapsed ? 'flex-col gap-2 px-2 py-4' : 'justify-between px-4 py-5'
          }`}
        >
          <NavLink
            to="/"
            className="flex items-center gap-3 font-bold text-lg tracking-tight min-h-[44px]"
            aria-label="VisionMate Home"
          >
            <span className="p-2 rounded-xl bg-teal-600 text-white shrink-0">
              <Eye className="w-6 h-6" aria-hidden="true" />
            </span>
            {!sidebarCollapsed && <span>VisionMate</span>}
          </NavLink>
          <button
            type="button"
            onClick={() => setSidebarCollapsed((c) => !c)}
            className="p-2 rounded-lg hover:bg-white/10 min-h-[44px] min-w-[44px] flex items-center justify-center"
            aria-label={sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          >
            {sidebarCollapsed ? (
              <PanelLeftOpen className="w-5 h-5" aria-hidden="true" />
            ) : (
              <PanelLeftClose className="w-5 h-5" aria-hidden="true" />
            )}
          </button>
        </div>

        <nav className="flex-1 min-h-0 p-3 space-y-1.5 overflow-y-auto">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === '/'}
              className={({ isActive }) =>
                `flex items-center gap-3 px-3 py-3 rounded-xl font-medium transition-colors min-h-[44px] ${
                  isActive
                    ? 'bg-teal-600 text-white shadow-sm'
                    : 'text-slate-200 hover:bg-white/10 hover:text-white'
                }`
              }
              title={sidebarCollapsed ? label : undefined}
            >
              <Icon className="w-5 h-5 shrink-0" aria-hidden="true" />
              {!sidebarCollapsed && <span className="truncate">{label}</span>}
            </NavLink>
          ))}
        </nav>

        {!sidebarCollapsed && (
          <div className="p-4 border-t border-white/10 text-xs text-slate-300 shrink-0 space-y-2">
            {user ? (
              <div className="flex items-center justify-between gap-2 pb-2 border-b border-white/10">
                <span className="truncate text-white font-medium">{user.email}</span>
                <button
                  type="button"
                  onClick={logout}
                  className="inline-flex items-center gap-1 px-2 py-1 rounded-lg bg-white/10 hover:bg-white/20 text-white shrink-0"
                  aria-label="Sign out"
                >
                  <LogOut className="w-3.5 h-3.5" aria-hidden="true" />
                  <span>Sign Out</span>
                </button>
              </div>
            ) : (
              <NavLink
                to="/login"
                className="flex items-center gap-2 px-3 py-2 rounded-xl bg-white/10 hover:bg-white/20 text-white font-semibold transition-colors"
              >
                <LogIn className="w-4 h-4 text-teal-300" aria-hidden="true" />
                <span>Sign In</span>
              </NavLink>
            )}
            <p className="font-semibold text-teal-300">Accessibility First</p>
            <p className="mt-1">Keyboard & screen-reader ready</p>
          </div>
        )}
      </aside>

      {/* Mobile Top Header */}
      <header className="md:hidden sticky top-0 z-30 flex items-center justify-between px-4 py-3 bg-[#0F2347] text-white shadow-sm">
        <NavLink to="/" className="flex items-center gap-2.5 font-bold text-lg min-h-[44px]">
          <span className="p-1.5 rounded-lg bg-teal-600">
            <Eye className="w-5 h-5" aria-hidden="true" />
          </span>
          <span>VisionMate</span>
        </NavLink>
        <button
          type="button"
          onClick={() => setMobileMenuOpen((o) => !o)}
          className="p-2 rounded-lg hover:bg-white/10 min-h-[44px] min-w-[44px] flex items-center justify-center"
          aria-expanded={mobileMenuOpen}
          aria-label="Toggle navigation menu"
        >
          {mobileMenuOpen ? <X className="w-6 h-6" /> : <Menu className="w-6 h-6" />}
        </button>
      </header>

      {/* Mobile Drawer */}
      {mobileMenuOpen && (
        <div
          className="md:hidden fixed inset-0 z-40 bg-black/50"
          onClick={() => setMobileMenuOpen(false)}
        >
          <nav
            aria-label="Mobile Navigation"
            className="w-72 max-w-[85vw] h-full bg-[#0F2347] text-white p-4 space-y-2 overflow-y-auto"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between pb-3 border-b border-white/10">
              <span className="font-bold text-lg">Menu</span>
              <button
                type="button"
                onClick={() => setMobileMenuOpen(false)}
                className="p-2 rounded-lg hover:bg-white/10 min-h-[44px] min-w-[44px] flex items-center justify-center"
                aria-label="Close navigation menu"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
              <NavLink
                key={to}
                to={to}
                end={to === '/'}
                onClick={() => setMobileMenuOpen(false)}
                className={({ isActive }) =>
                  `flex items-center gap-3 px-4 py-3 rounded-xl font-medium min-h-[44px] ${
                    isActive ? 'bg-teal-600 text-white' : 'text-slate-200 hover:bg-white/10'
                  }`
                }
              >
                <Icon className="w-5 h-5 shrink-0" aria-hidden="true" />
                <span>{label}</span>
              </NavLink>
            ))}
          </nav>
        </div>
      )}

      {/* Independently Scrollable Main Content Area */}
      <main
        id="main-content"
        tabIndex={-1}
        className="flex-1 min-w-0 min-h-0 md:h-full md:overflow-y-auto px-4 sm:px-6 lg:px-8 py-6 pb-24 md:pb-8 focus:outline-none"
      >
        <div className="max-w-7xl w-full mx-auto">
          <GlobalAudioNavBar />
          <ErrorBoundary>{children}</ErrorBoundary>
        </div>
      </main>

      {/* Mobile Bottom Navigation Bar */}
      <nav
        aria-label="Quick Mobile Navigation"
        className="md:hidden fixed bottom-0 inset-x-0 z-30 bg-[#0F2347] text-white border-t border-white/15 flex justify-around items-center px-1 py-1"
      >
        {MOBILE_BOTTOM_ITEMS.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            className={({ isActive }) =>
              `flex flex-col items-center justify-center py-1.5 px-2 rounded-lg text-xs min-h-[48px] min-w-[56px] ${
                isActive ? 'text-teal-300 font-semibold' : 'text-slate-300'
              }`
            }
          >
            <Icon className="w-5 h-5 mb-0.5" aria-hidden="true" />
            <span>{label}</span>
          </NavLink>
        ))}
      </nav>
    </div>
  );
}

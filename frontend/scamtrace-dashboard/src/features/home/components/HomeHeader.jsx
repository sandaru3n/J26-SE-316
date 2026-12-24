import { useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { LayoutDashboard, Menu, Radar, X } from 'lucide-react'
import Logo from '../../../components/Logo.jsx'
import { useAuth } from '../../auth/hooks/useAuth.js'

const SECTION_LINKS = [
  { hash: '#top', label: 'Home' },
  { to: '/threats', label: 'Threats' },
  { hash: '#how-it-works', label: 'How It Works' },
  { hash: '#modules', label: 'Modules' },
  { hash: '#research', label: 'Research' },
]

function linkTarget(link) {
  return link.to || { pathname: '/', hash: link.hash }
}

function linkActive(link, pathname) {
  if (link.to) return pathname === link.to || pathname.startsWith(`${link.to}/`)
  return pathname === '/'
}

export default function HomeHeader() {
  const { user, loading } = useAuth()
  const { pathname } = useLocation()
  const [open, setOpen] = useState(false)

  return (
    <header className="fixed top-0 z-50 w-full border-b border-st-container bg-white/95 shadow-[0_2px_12px_rgba(7,28,140,0.08)] backdrop-blur-md">
      <div className="mx-auto flex h-20 w-full max-w-7xl items-center justify-between gap-4 px-4 lg:px-12">
        <Link to={{ pathname: '/', hash: '#top' }} aria-label="ScamTrace home">
          <Logo className="h-10" />
        </Link>

        <nav className="hidden items-center gap-1 lg:flex" aria-label="Home page sections">
          {SECTION_LINKS.map((link) => {
            const active = linkActive(link, pathname)
            return (
              <Link
                key={link.to || link.hash}
                to={linkTarget(link)}
                className={`rounded-lg px-4 py-2 text-sm font-semibold transition-all ${
                  active ? 'bg-st-low text-st-navy' : 'text-st-muted hover:bg-st-low hover:text-st-ink'
                }`}
              >
                {link.label}
              </Link>
            )
          })}
        </nav>

        <div className="flex items-center gap-3">
          {!loading && !user && (
            <>
              <Link to="/login" className="hidden px-2 py-1 text-sm font-semibold text-st-navy transition-colors hover:text-st-blue-dark sm:inline-flex">
                Login
              </Link>
              <Link
                to="/register"
                className="inline-flex items-center gap-1.5 rounded-xl bg-st-blue px-5 py-2.5 text-sm font-semibold text-white shadow-[0_4px_14px_rgba(7,28,140,0.2)] transition-all hover:bg-st-navy-2 hover:shadow-[0_6px_20px_rgba(7,28,140,0.3)]"
              >
                <Radar className="h-4 w-4" aria-hidden="true" />
                Get Started
              </Link>
            </>
          )}
          {!loading && user && (
            <>
              <span className="hidden text-sm font-medium text-st-muted sm:inline">{user.name}</span>
              <Link
                to="/dashboard"
                className="inline-flex items-center gap-1.5 rounded-xl bg-st-blue px-5 py-2.5 text-sm font-semibold text-white shadow-[0_4px_14px_rgba(7,28,140,0.2)] transition-all hover:bg-st-navy-2"
              >
                <LayoutDashboard className="h-4 w-4" aria-hidden="true" />
                Dashboard
              </Link>
            </>
          )}
          <button
            type="button"
            className="inline-flex h-10 w-10 items-center justify-center rounded-lg text-st-navy ring-1 ring-st-container lg:hidden"
            aria-expanded={open}
            aria-label={open ? 'Close menu' : 'Open menu'}
            onClick={() => setOpen((value) => !value)}
          >
            {open ? <X className="h-5 w-5" aria-hidden="true" /> : <Menu className="h-5 w-5" aria-hidden="true" />}
          </button>
        </div>
      </div>

      {open && (
        <nav className="border-t border-st-container bg-white px-4 py-3 lg:hidden" aria-label="Mobile page sections">
          <div className="mx-auto flex max-w-7xl flex-col gap-1">
            {SECTION_LINKS.map((link) => (
              <Link
                key={link.to || link.hash}
                to={linkTarget(link)}
                onClick={() => setOpen(false)}
                className={`rounded-lg px-3 py-2.5 text-sm font-semibold ${
                  linkActive(link, pathname) ? 'bg-st-low text-st-navy' : 'text-st-muted'
                }`}
              >
                {link.label}
              </Link>
            ))}
            {!loading && !user && (
              <Link to="/login" onClick={() => setOpen(false)} className="rounded-lg px-3 py-2.5 text-sm font-semibold text-st-navy sm:hidden">
                Login
              </Link>
            )}
          </div>
        </nav>
      )}
    </header>
  )
}

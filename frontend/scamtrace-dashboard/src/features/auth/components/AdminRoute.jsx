import { Link, Navigate, useLocation } from 'react-router-dom'
import { ShieldOff } from 'lucide-react'
import { useAuth } from '../hooks/useAuth.js'
import AuthLoading from './AuthLoading.jsx'

/** UX guard only — /api/admin/* is protected by requireAuth + requireRole("ADMIN") on the gateway. */
export default function AdminRoute({ children }) {
  const { isAuthenticated, isAdmin, loading } = useAuth()
  const location = useLocation()

  if (loading) return <AuthLoading light />
  if (!isAuthenticated) return <Navigate to="/login" replace state={{ from: location }} />
  if (!isAdmin) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-st-surface px-4 py-16 font-inter text-st-ink">
        <div className="w-full max-w-md rounded-xl bg-white p-8 text-center shadow-sm ring-1 ring-st-container/60">
          <ShieldOff className="mx-auto h-10 w-10 text-st-error" aria-hidden="true" />
          <h1 className="mt-4 font-manrope text-xl font-bold text-st-navy">Access denied</h1>
          <p className="mt-2 text-sm text-st-muted">This area is only available to administrators.</p>
          <Link to="/dashboard" className="mt-5 inline-block text-sm font-semibold text-st-blue-dark hover:underline">
            Back to dashboard
          </Link>
        </div>
      </main>
    )
  }
  return children
}

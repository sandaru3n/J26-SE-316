import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowLeft, CircleAlert } from 'lucide-react'
import api, { getErrorMessage } from '../../../api/api.js'
import AppShell from '../../../components/AppShell.jsx'
import { useAuth } from '../../auth/hooks/useAuth.js'
import ConfirmDialog from '../components/ConfirmDialog.jsx'

function RoleBadge({ role }) {
  return (
    <span className={`rounded-full px-2.5 py-0.5 text-xs font-bold ${role === 'ADMIN' ? 'bg-st-navy text-white' : 'bg-st-container text-st-navy'}`}>
      {role}
    </span>
  )
}

function StatusBadge({ active }) {
  return (
    <span className={`rounded-full px-2.5 py-0.5 text-xs font-bold ${active ? 'bg-emerald-50 text-emerald-700' : 'bg-st-error-bg text-st-error-ink'}`}>
      {active ? 'Active' : 'Disabled'}
    </span>
  )
}

function UserActions({ user, self, onStatus, onRole }) {
  return (
    <div className="flex flex-wrap gap-2">
      <button type="button" disabled={self} title={self ? 'You cannot change your own status' : undefined}
              onClick={onStatus}
              className={`rounded-lg px-3 py-1.5 text-xs font-semibold disabled:cursor-not-allowed disabled:opacity-40 ${
                user.is_active ? 'bg-st-error-bg text-st-error-ink hover:bg-red-100' : 'bg-emerald-50 text-emerald-700 hover:bg-emerald-100'
              }`}>
        {user.is_active ? 'Deactivate' : 'Activate'}
      </button>
      <button type="button" disabled={self} title={self ? 'You cannot change your own role' : undefined}
              onClick={onRole}
              className="rounded-lg bg-st-low px-3 py-1.5 text-xs font-semibold text-st-navy hover:bg-st-container disabled:cursor-not-allowed disabled:opacity-40">
        {user.role === 'USER' ? 'Make ADMIN' : 'Make USER'}
      </button>
    </div>
  )
}

function describe(action) {
  const { user, type } = action
  if (type === 'status') {
    return user.is_active
      ? { title: 'Deactivate user?', message: `${user.name} (${user.email}) will be signed out and cannot log in until reactivated.`, label: 'Deactivate', danger: true }
      : { title: 'Activate user?', message: `${user.name} (${user.email}) will be able to log in again.`, label: 'Activate', danger: false }
  }
  return user.role === 'USER'
    ? { title: 'Grant administrator role?', message: `${user.name} will be able to manage all users and view all analyses.`, label: 'Make ADMIN', danger: true }
    : { title: 'Remove administrator role?', message: `${user.name} will become a regular USER.`, label: 'Make USER', danger: false }
}

export default function UserManagement() {
  const { user: currentUser } = useAuth()
  const [users, setUsers] = useState(null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [pending, setPending] = useState(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    let active = true
    api
      .get('/admin/users')
      .then(({ data }) => active && setUsers(data.users))
      .catch((err) => active && setError(getErrorMessage(err, 'Unable to load users.')))
    return () => {
      active = false
    }
  }, [])

  const cancel = useCallback(() => setPending(null), [])

  async function confirm() {
    const { user, type } = pending
    setBusy(true)
    setError('')
    try {
      const { data } = type === 'status'
        ? await api.patch(`/admin/users/${user.id}/status`, { is_active: !user.is_active })
        : await api.patch(`/admin/users/${user.id}/role`, { role: user.role === 'USER' ? 'ADMIN' : 'USER' })
      setUsers((list) => list.map((item) => (item.id === data.user.id ? data.user : item)))
      setNotice(`${data.message}: ${data.user.email}`)
    } catch (err) {
      setError(getErrorMessage(err, 'The change could not be saved.'))
    } finally {
      setBusy(false)
      setPending(null)
    }
  }

  const dialog = pending && describe(pending)

  return (
    <AppShell title="User Management" section={{ label: 'Admin', to: '/admin' }}>
      <div className="flex w-full flex-col gap-6 px-4 py-8 md:px-8">
        <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-center">
          <div className="flex flex-col gap-1">
            <span className="w-fit rounded-full bg-st-container px-2 py-0.5 text-[0.6875rem] font-bold uppercase tracking-widest text-st-blue-dark">
              Administration
            </span>
            <h1 className="font-manrope text-[1.75rem] font-bold tracking-tight text-st-navy lg:text-4xl">User Management</h1>
            <p className="max-w-2xl text-base text-st-muted">Activate, deactivate and change user roles.</p>
          </div>
          <Link to="/admin" className="inline-flex w-fit items-center gap-1 text-sm font-semibold text-st-blue-dark hover:underline">
            <ArrowLeft className="h-4 w-4" aria-hidden="true" /> Admin Dashboard
          </Link>
        </div>

        {error && (
          <div role="alert" className="flex items-start gap-2 rounded-lg bg-st-error-bg p-3 text-sm text-st-error-ink">
            <CircleAlert className="mt-0.5 h-[18px] w-[18px] shrink-0" aria-hidden="true" /> {error}
          </div>
        )}
        {notice && <p role="status" className="rounded-lg bg-emerald-50 p-3 text-sm text-emerald-800">{notice}</p>}
        {!users && !error && <p className="text-sm text-st-muted">Loading users…</p>}

        {users && (
          <>
            <section className="space-y-3 md:hidden">
              {users.map((user) => {
                const self = user.id === currentUser?.id
                return (
                  <article key={user.id} className="rounded-xl bg-white p-4 shadow-sm ring-1 ring-st-container/60">
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <p className="truncate text-base font-semibold text-st-navy">
                          {user.name}{self && <span className="ml-2 text-xs font-medium text-st-muted">(you)</span>}
                        </p>
                        <p className="truncate text-sm text-st-muted">{user.email}</p>
                      </div>
                      <StatusBadge active={user.is_active} />
                    </div>
                    <div className="mt-3 flex flex-wrap items-center gap-2">
                      <RoleBadge role={user.role} />
                      <span className="text-xs text-st-muted">Joined {new Date(user.created_at).toLocaleDateString()}</span>
                    </div>
                    <div className="mt-4">
                      <UserActions
                        user={user}
                        self={self}
                        onStatus={() => setPending({ user, type: 'status' })}
                        onRole={() => setPending({ user, type: 'role' })}
                      />
                    </div>
                  </article>
                )
              })}
            </section>

            <section className="hidden overflow-x-auto rounded-xl bg-white p-4 shadow-sm ring-1 ring-st-container/60 md:block sm:p-6">
              <table className="w-full text-left">
                <thead>
                  <tr className="bg-st-low/60 text-[0.6875rem] font-bold uppercase tracking-wider text-st-outline">
                    <th className="rounded-l-lg px-3 py-2">Name</th>
                    <th className="px-3 py-2">Email</th>
                    <th className="px-3 py-2">Role</th>
                    <th className="px-3 py-2">Status</th>
                    <th className="px-3 py-2">Created</th>
                    <th className="rounded-r-lg px-3 py-2 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-st-container">
                  {users.map((user) => {
                    const self = user.id === currentUser?.id
                    return (
                      <tr key={user.id} className="align-middle">
                        <td className="px-3 py-3 text-sm font-semibold text-st-navy">
                          {user.name}{self && <span className="ml-2 text-xs font-medium text-st-muted">(you)</span>}
                        </td>
                        <td className="px-3 py-3 text-sm text-st-muted">{user.email}</td>
                        <td className="px-3 py-3"><RoleBadge role={user.role} /></td>
                        <td className="px-3 py-3"><StatusBadge active={user.is_active} /></td>
                        <td className="whitespace-nowrap px-3 py-3 text-sm text-st-muted">{new Date(user.created_at).toLocaleDateString()}</td>
                        <td className="px-3 py-3">
                          <div className="flex justify-end">
                            <UserActions
                              user={user}
                              self={self}
                              onStatus={() => setPending({ user, type: 'status' })}
                              onRole={() => setPending({ user, type: 'role' })}
                            />
                          </div>
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </section>
          </>
        )}
      </div>

      {dialog && (
        <ConfirmDialog title={dialog.title} message={dialog.message} confirmLabel={dialog.label}
                       danger={dialog.danger} busy={busy} onConfirm={confirm} onCancel={cancel} />
      )}
    </AppShell>
  )
}

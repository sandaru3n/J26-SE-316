import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Activity, CircleAlert, GitBranch, ShieldCheck, Users, UserX } from 'lucide-react'
import api, { getErrorMessage } from '../../../api/api.js'
import AppShell from '../../../components/AppShell.jsx'

function formatDate(value) {
  return new Date(value).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
}

function Stat({ icon: Icon, iconClass, label, value }) {
  return (
    <div className="flex items-center gap-4 rounded-xl bg-white p-5 shadow-sm ring-1 ring-st-container/60">
      <span className={`flex h-12 w-12 shrink-0 items-center justify-center rounded-xl ${iconClass}`}>
        <Icon className="h-6 w-6" aria-hidden="true" />
      </span>
      <div>
        <p className="font-manrope text-3xl font-extrabold leading-none text-st-navy">{value}</p>
        <p className="mt-1 text-sm font-semibold text-st-muted">{label}</p>
      </div>
    </div>
  )
}

function RecentList({ title, items, empty, render }) {
  return (
    <section className="rounded-xl bg-white p-6 shadow-sm ring-1 ring-st-container/60">
      <h2 className="font-manrope text-lg font-bold text-st-navy">{title}</h2>
      {items?.length ? (
        <ul className="mt-4 divide-y divide-st-container">{items.slice(0, 6).map(render)}</ul>
      ) : (
        <p className="mt-4 text-sm text-st-muted">{empty}</p>
      )}
    </section>
  )
}

export default function AdminDashboard() {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    Promise.all([api.get('/admin/users'), api.get('/admin/analyses'), api.get('/admin/code-audits')])
      .then(([users, analyses, scans]) => {
        if (active) setData({ users: users.data.users, analyses: analyses.data.analyses, scans: scans.data.scans })
      })
      .catch((err) => active && setError(getErrorMessage(err, 'Unable to load admin data.')))
    return () => {
      active = false
    }
  }, [])

  const users = data?.users || []

  return (
    <AppShell title="Admin Dashboard">
      <div className="flex w-full flex-col gap-6 px-4 py-8 md:px-8">
        <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-center">
          <div className="flex flex-col gap-1">
            <span className="w-fit rounded-full bg-st-container px-2 py-0.5 text-[0.6875rem] font-bold uppercase tracking-widest text-st-blue-dark">
              Administration
            </span>
            <h1 className="font-manrope text-[1.75rem] font-bold tracking-tight text-st-navy lg:text-4xl">Admin Dashboard</h1>
            <p className="max-w-2xl text-base text-st-muted">Review users, analyses and repository audits across ScamTrace.</p>
          </div>
          <Link to="/admin/users"
                className="flex w-fit items-center gap-1.5 rounded-lg bg-st-blue px-5 py-2.5 text-sm font-semibold text-white shadow-md transition hover:bg-st-blue-dark">
            <Users className="h-4 w-4" aria-hidden="true" /> Manage users
          </Link>
        </div>

        {error && (
          <div role="alert" className="flex items-start gap-2 rounded-lg bg-st-error-bg p-3 text-sm text-st-error-ink">
            <CircleAlert className="mt-0.5 h-[18px] w-[18px] shrink-0" aria-hidden="true" /> {error}
          </div>
        )}
        {!data && !error && <p className="text-sm text-st-muted">Loading admin data…</p>}

        {data && (
          <>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-5">
              <Stat icon={Users} iconClass="bg-st-blue/15 text-st-blue" label="Users" value={users.length} />
              <Stat icon={ShieldCheck} iconClass="bg-st-fixed text-st-blue-dark" label="Admins" value={users.filter((user) => user.role === 'ADMIN').length} />
              <Stat icon={UserX} iconClass="bg-st-error-bg text-st-error" label="Disabled" value={users.filter((user) => !user.is_active).length} />
              <Stat icon={Activity} iconClass="bg-amber-100 text-amber-800" label="Analyses" value={data.analyses.length} />
              <Stat icon={GitBranch} iconClass="bg-st-highest text-st-navy-2" label="Repo audits" value={data.scans.length} />
            </div>

            <div className="grid gap-4 lg:grid-cols-2">
              <RecentList
                title="Recent analyses"
                items={data.analyses}
                empty="No analyses yet."
                render={(item) => (
                  <li key={item.analysis_id} className="flex flex-col gap-1 py-3 sm:flex-row sm:items-center sm:justify-between">
                    <div className="min-w-0">
                      <p className="truncate text-sm font-semibold text-st-navy">{item.input?.url || item.input?.repoUrl || item.input?.socialText || 'Text analysis'}</p>
                      <p className="text-xs text-st-muted">{item.owner_email} · {formatDate(item.created_at)}</p>
                    </div>
                    {item.final_label && (
                      <span className="w-fit rounded-full bg-st-low px-2.5 py-0.5 text-xs font-semibold text-st-navy">{item.final_label}</span>
                    )}
                  </li>
                )}
              />
              <RecentList
                title="Recent repository audits"
                items={data.scans}
                empty="No repository audits yet."
                render={(item) => (
                  <li key={item.scan_id} className="flex flex-col gap-1 py-3 sm:flex-row sm:items-center sm:justify-between">
                    <div className="min-w-0">
                      <Link to={`/code-audit/report?scan=${encodeURIComponent(item.scan_id)}`}
                            className="block truncate text-sm font-semibold text-st-blue-dark hover:underline">
                        {item.repository_url.replace('https://github.com/', '')}
                      </Link>
                      <p className="text-xs text-st-muted">{item.owner_email} · {formatDate(item.created_at)}</p>
                    </div>
                    <span className="w-fit rounded-full bg-st-low px-2.5 py-0.5 text-xs font-semibold capitalize text-st-navy">{item.status}</span>
                  </li>
                )}
              />
            </div>

            <section className="rounded-xl bg-white p-6 shadow-sm ring-1 ring-st-container/60">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <h2 className="font-manrope text-lg font-bold text-st-navy">Users</h2>
                <Link to="/admin/users" className="text-sm font-semibold text-st-blue-dark hover:underline">View all users</Link>
              </div>
              <div className="mt-4 overflow-x-auto">
                <table className="w-full text-left">
                  <thead>
                    <tr className="bg-st-low/60 text-[0.6875rem] font-bold uppercase tracking-wider text-st-outline">
                      <th className="rounded-l-lg px-3 py-2">Name</th>
                      <th className="px-3 py-2">Email</th>
                      <th className="px-3 py-2">Role</th>
                      <th className="rounded-r-lg px-3 py-2">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-st-container">
                    {users.slice(0, 5).map((user) => (
                      <tr key={user.id}>
                        <td className="px-3 py-3 text-sm font-semibold text-st-navy">{user.name}</td>
                        <td className="px-3 py-3 text-sm text-st-muted">{user.email}</td>
                        <td className="px-3 py-3">
                          <span className={`rounded-full px-2.5 py-0.5 text-xs font-bold ${user.role === 'ADMIN' ? 'bg-st-navy text-white' : 'bg-st-container text-st-navy'}`}>
                            {user.role}
                          </span>
                        </td>
                        <td className="px-3 py-3">
                          <span className={`rounded-full px-2.5 py-0.5 text-xs font-bold ${user.is_active ? 'bg-emerald-50 text-emerald-700' : 'bg-st-error-bg text-st-error-ink'}`}>
                            {user.is_active ? 'Active' : 'Disabled'}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          </>
        )}
      </div>
    </AppShell>
  )
}

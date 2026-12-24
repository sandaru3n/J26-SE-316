import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, Images, Search, SearchX, ShieldAlert, Layers, Globe, X } from 'lucide-react'
import HomeHeader from '../../home/components/HomeHeader.jsx'
import { listSocialVisualResults } from '../../social-visual/api/socialVisualApi.js'

const LEVELS = {
  HIGH: 'bg-st-error-bg text-st-error-ink',
  MEDIUM: 'bg-amber-100 text-amber-800',
  LOW: 'bg-emerald-50 text-emerald-700',
}

const RISK_LEVELS = ['HIGH', 'MEDIUM', 'LOW']

function formatDate(value) {
  return new Date(value).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
}

function platformLabel(value) {
  if (!value) return 'Unknown'
  return value === 'x' ? 'X' : value.charAt(0).toUpperCase() + value.slice(1)
}

function uniqueValues(results, key) {
  return [...new Set(results.map((item) => item[key]).filter(Boolean))].sort((a, b) => a.localeCompare(b))
}

const selectClass = 'w-full rounded-lg bg-st-low/60 px-3 py-2.5 text-sm text-st-navy outline-none ring-1 ring-st-container focus:bg-white focus:ring-2 focus:ring-st-blue-dark'

function Stat({ icon: Icon, label, value }) {
  return (
    <div className="flex items-center gap-3 rounded-xl bg-white p-4 shadow-sm ring-1 ring-st-container/60">
      <span className="flex h-10 w-10 items-center justify-center rounded-lg bg-st-low text-st-blue-dark">
        <Icon className="h-5 w-5" aria-hidden="true" />
      </span>
      <div>
        <p className="font-manrope text-2xl font-extrabold leading-none text-st-navy">{value}</p>
        <p className="mt-1 text-xs font-semibold text-st-muted">{label}</p>
      </div>
    </div>
  )
}

export default function Threats() {
  const [results, setResults] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [query, setQuery] = useState('')
  const [platform, setPlatform] = useState('')
  const [risk, setRisk] = useState('')
  const [threat, setThreat] = useState('')

  useEffect(() => {
    let active = true
    listSocialVisualResults()
      .then((rows) => { if (active) setResults(rows) })
      .catch((err) => { if (active) setError(err.message) })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [])

  const platforms = useMemo(() => uniqueValues(results, 'platform'), [results])
  const threats = useMemo(() => uniqueValues(results, 'detected_threat'), [results])
  const filtered = query.trim() !== '' || platform !== '' || risk !== '' || threat !== ''
  const highRisk = results.filter((item) => item.risk_level === 'HIGH').length

  const visible = useMemo(() => {
    const term = query.trim().toLowerCase()
    return results.filter((item) => {
      if (platform && item.platform !== platform) return false
      if (risk && item.risk_level !== risk) return false
      if (threat && item.detected_threat !== threat) return false
      if (!term) return true
      return [item.platform, item.post_text, item.embedded_url, item.source_url, item.detected_threat, item.detected_brand, item.conclusion]
        .some((value) => (value || '').toLowerCase().includes(term))
    })
  }, [query, platform, risk, threat, results])

  function clearFilters() {
    setQuery('')
    setPlatform('')
    setRisk('')
    setThreat('')
  }

  return (
    <div className="min-h-screen bg-st-surface font-inter text-st-ink">
      <HomeHeader />
      <div className="mx-auto flex w-full max-w-6xl flex-col gap-6 px-4 pb-16 pt-28 lg:px-8">
        <header className="flex flex-col gap-2">
          <span className="w-fit rounded-full bg-st-container px-2 py-0.5 text-[0.6875rem] font-bold uppercase tracking-widest text-st-blue-dark">
            Social visual results
          </span>
          <h1 className="font-manrope text-[1.75rem] font-bold tracking-tight text-st-navy lg:text-4xl">Threats</h1>
          <p className="max-w-3xl text-base text-st-muted">
            Saved social media analysis results. Anyone can open this page, filter the list, and review a result.
          </p>
        </header>

        <div className="grid gap-3 sm:grid-cols-3">
          <Stat icon={Layers} label="Saved results" value={loading ? '–' : results.length} />
          <Stat icon={ShieldAlert} label="High-risk results" value={loading ? '–' : highRisk} />
          <Stat icon={Globe} label="Platforms" value={loading ? '–' : platforms.length} />
        </div>

        <section className="rounded-xl bg-white p-4 shadow-sm ring-1 ring-st-container/60 sm:p-5" aria-label="Filter saved results">
          <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
            <label className="block md:col-span-2 xl:col-span-1">
              <span className="mb-1 block text-xs font-semibold text-st-muted">Search</span>
              <span className="relative block">
                <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-st-outline" aria-hidden="true" />
                <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Post text, brand or URL"
                       className="w-full rounded-lg bg-st-low/60 py-2.5 pl-9 pr-3 text-sm text-st-navy outline-none ring-1 ring-st-container focus:bg-white focus:ring-2 focus:ring-st-blue-dark" />
              </span>
            </label>

            <label className="block">
              <span className="mb-1 block text-xs font-semibold text-st-muted">Platform</span>
              <select value={platform} onChange={(event) => setPlatform(event.target.value)} className={selectClass}>
                <option value="">All platforms</option>
                {platforms.map((value) => <option key={value} value={value}>{platformLabel(value)}</option>)}
              </select>
            </label>

            <label className="block">
              <span className="mb-1 block text-xs font-semibold text-st-muted">Risk level</span>
              <select value={risk} onChange={(event) => setRisk(event.target.value)} className={selectClass}>
                <option value="">All risk levels</option>
                {RISK_LEVELS.map((value) => <option key={value} value={value}>{value}</option>)}
              </select>
            </label>

            <label className="block">
              <span className="mb-1 block text-xs font-semibold text-st-muted">Threat</span>
              <select value={threat} onChange={(event) => setThreat(event.target.value)} className={selectClass}>
                <option value="">All threats</option>
                {threats.map((value) => <option key={value} value={value}>{value}</option>)}
              </select>
            </label>
          </div>

          <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
            <p className="text-sm text-st-muted">
              {loading ? 'Loading saved results…' : `Showing ${visible.length} of ${results.length} results`}
            </p>
            {filtered && (
              <button type="button" onClick={clearFilters}
                      className="inline-flex items-center gap-1 rounded-lg bg-st-low px-3 py-1.5 text-xs font-semibold text-st-navy hover:bg-st-container">
                <X className="h-3.5 w-3.5" aria-hidden="true" /> Clear filters
              </button>
            )}
          </div>
        </section>

        {error && <p role="alert" className="rounded-lg bg-st-error-bg p-4 text-sm text-st-error-ink">{error}</p>}

        {loading && (
          <div className="grid gap-4" aria-hidden="true">
            {[0, 1, 2].map((key) => <div key={key} className="st-shimmer h-32 rounded-xl" />)}
          </div>
        )}

        {!loading && !error && visible.length === 0 && (
          <div className="flex flex-col items-center rounded-xl bg-white px-4 py-14 text-center shadow-sm ring-1 ring-st-container/60">
            <SearchX className="mb-3 h-8 w-8 text-st-outline" aria-hidden="true" />
            <h2 className="font-manrope text-lg font-semibold text-st-navy">{filtered ? 'No matching results' : 'No saved results yet'}</h2>
            <p className="mt-1 max-w-md text-sm text-st-muted">
              {filtered ? 'Try a different search or clear the filters.' : 'Analyze a social post and the result will appear here.'}
            </p>
            {filtered ? (
              <button type="button" onClick={clearFilters} className="mt-4 rounded-lg bg-st-navy px-4 py-2 text-sm font-semibold text-white">
                Clear filters
              </button>
            ) : (
              <Link to="/social-visual-analysis" className="mt-4 rounded-lg bg-st-navy px-4 py-2 text-sm font-semibold text-white">
                Analyze a social post
              </Link>
            )}
          </div>
        )}

        <div className="grid gap-4">
          {visible.map((item) => (
            <Link key={item.result_id} to={`/threats/${item.result_id}`}
                  className="group rounded-xl bg-white p-5 shadow-sm ring-1 ring-st-container/60 transition hover:-translate-y-0.5 hover:shadow-md">
              <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
                <div className="flex min-w-0 items-start gap-3">
                  <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-st-low text-st-blue-dark">
                    <Images className="h-5 w-5" aria-hidden="true" />
                  </span>
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="rounded-full bg-st-low px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wide text-st-blue-dark">
                        {platformLabel(item.platform)}
                      </span>
                      {item.detected_brand && (
                        <span className="rounded-full bg-st-container px-2.5 py-0.5 text-[11px] font-semibold text-st-navy">
                          {item.detected_brand}
                        </span>
                      )}
                    </div>
                    <h2 className="mt-2 font-manrope text-lg font-bold text-st-navy">
                      {item.detected_threat || 'Social visual analysis'}
                    </h2>
                    <p className="mt-1 line-clamp-2 text-sm text-st-muted">{item.post_text || 'No post text'}</p>
                    {item.conclusion && <p className="mt-2 line-clamp-2 text-sm text-st-ink">{item.conclusion}</p>}
                  </div>
                </div>
                <div className="flex shrink-0 flex-row items-center justify-between gap-3 sm:flex-col sm:items-end">
                  <span className={`rounded-full px-2.5 py-0.5 text-xs font-bold ${LEVELS[item.risk_level] || LEVELS.LOW}`}>
                    {item.risk_level || 'LOW'}{item.risk_score != null ? ` · ${item.risk_score}` : ''}
                  </span>
                  <span className="text-xs text-st-outline">{formatDate(item.created_at)}</span>
                  <span className="inline-flex items-center gap-1 text-xs font-semibold text-st-blue-dark">
                    View result <ArrowRight className="h-3.5 w-3.5 transition group-hover:translate-x-0.5" aria-hidden="true" />
                  </span>
                </div>
              </div>
            </Link>
          ))}
        </div>
      </div>
    </div>
  )
}

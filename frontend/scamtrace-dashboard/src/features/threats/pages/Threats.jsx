import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { Images, Search, SearchX, X } from 'lucide-react'
import HomeHeader from '../../home/components/HomeHeader.jsx'
import { listSocialVisualResults } from '../../social-visual/api/socialVisualApi.js'

const LEVELS = {
  HIGH: 'bg-st-error-bg text-st-error-ink',
  MEDIUM: 'bg-amber-100 text-amber-800',
  LOW: 'bg-st-container text-st-navy',
}

const RISK_LEVELS = ['HIGH', 'MEDIUM', 'LOW']

function formatDate(value) {
  return new Date(value).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
}

function platformLabel(value) {
  return value === 'x' ? 'X' : value.charAt(0).toUpperCase() + value.slice(1)
}

function uniqueValues(results, key) {
  return [...new Set(results.map((item) => item[key]).filter(Boolean))].sort((a, b) => a.localeCompare(b))
}

const selectClass = 'w-full rounded-lg bg-white px-3 py-2.5 text-sm text-st-navy outline-none ring-1 ring-st-container focus:ring-2 focus:ring-st-blue-dark'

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
      <div className="mx-auto flex w-full max-w-5xl flex-col gap-6 px-4 pb-16 pt-28 lg:px-8">
        <header className="flex flex-col gap-1">
          <span className="w-fit rounded-full bg-st-container px-2 py-0.5 text-[0.6875rem] font-bold uppercase tracking-widest text-st-blue-dark">
            Social visual results
          </span>
          <h1 className="font-manrope text-[1.75rem] font-bold tracking-tight text-st-navy lg:text-4xl">Threats</h1>
          <p className="max-w-3xl text-base text-st-muted">
            Saved social media analysis results. Anyone can open this page and review a result.
          </p>
        </header>

        <section className="rounded-xl bg-white p-4 shadow-sm ring-1 ring-st-container/60" aria-label="Filter saved results">
          <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
            <label className="block md:col-span-2 xl:col-span-1">
              <span className="mb-1 block text-xs font-semibold text-st-muted">Search</span>
              <span className="relative block">
                <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-st-outline" aria-hidden="true" />
                <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Post text, brand or URL"
                       className="w-full rounded-lg bg-white py-2.5 pl-9 pr-3 text-sm text-st-navy outline-none ring-1 ring-st-container focus:ring-2 focus:ring-st-blue-dark" />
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
                  className="rounded-xl bg-white p-5 shadow-sm ring-1 ring-st-container/60 transition hover:-translate-y-0.5 hover:shadow-md">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="flex items-start gap-3">
                  <span className="flex h-10 w-10 items-center justify-center rounded-lg bg-st-low text-st-blue-dark">
                    <Images className="h-5 w-5" aria-hidden="true" />
                  </span>
                  <div>
                    <p className="text-sm font-semibold capitalize text-st-navy">{item.platform} · {item.detected_threat || 'Social visual analysis'}</p>
                    <p className="mt-1 line-clamp-2 text-sm text-st-muted">{item.post_text || 'No post text'}</p>
                  </div>
                </div>
                <div className="flex flex-col items-end gap-1">
                  <span className={`rounded-full px-2.5 py-0.5 text-xs font-bold ${LEVELS[item.risk_level] || LEVELS.LOW}`}>
                    {item.risk_level || 'LOW'}{item.risk_score != null ? ` · ${item.risk_score}` : ''}
                  </span>
                  <span className="text-xs text-st-outline">{formatDate(item.created_at)}</span>
                </div>
              </div>
            </Link>
          ))}
        </div>
      </div>
    </div>
  )
}

import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, ExternalLink } from 'lucide-react'
import HomeHeader from '../../home/components/HomeHeader.jsx'
import ThreatAssessment from '../../social-visual/components/ThreatAssessment.jsx'
import ThreatCategoryCard from '../../social-visual/components/ThreatCategoryCard.jsx'
import { getSocialVisualResult } from '../../social-visual/api/socialVisualApi.js'

function formatDate(value) {
  return new Date(value).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
}

function platformLabel(value) {
  if (!value) return 'Unknown'
  return value === 'x' ? 'X' : value.charAt(0).toUpperCase() + value.slice(1)
}

function LinkRow({ label, href }) {
  if (!href) return null
  return (
    <a href={href} target="_blank" rel="noreferrer"
       className="flex min-w-0 items-start gap-3 rounded-xl bg-st-low/70 px-4 py-3 text-st-navy ring-1 ring-st-container hover:bg-st-container">
      <ExternalLink className="mt-1 h-4 w-4 shrink-0 text-st-blue-dark" aria-hidden="true" />
      <span className="min-w-0">
        <span className="block text-sm font-semibold text-st-muted">{label}</span>
        <span className="break-all text-base">{href}</span>
      </span>
    </a>
  )
}

function Section({ title, children }) {
  return (
    <section className="rounded-xl bg-white p-6 shadow-sm ring-1 ring-st-container/60">
      <h2 className="font-manrope text-xl font-bold text-st-navy">{title}</h2>
      <div className="mt-4">{children}</div>
    </section>
  )
}

export default function ThreatDetail() {
  const { resultId } = useParams()
  const [record, setRecord] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    setRecord(null)
    setError('')
    getSocialVisualResult(resultId)
      .then((row) => { if (active) setRecord(row) })
      .catch((err) => { if (active) setError(err.message) })
    return () => { active = false }
  }, [resultId])

  const analysis = record?.result
  const assessment = analysis?.assessment
  const destination = analysis?.destination
  const evidence = assessment?.evidence || []

  return (
    <div className="min-h-screen bg-st-surface font-inter text-st-ink">
      <HomeHeader />
      <div className="mx-auto flex w-full max-w-5xl flex-col gap-5 px-4 pb-16 pt-28 lg:px-8">
        <Link to="/threats" className="flex w-fit items-center gap-1 text-base font-semibold text-st-blue-dark hover:underline">
          <ArrowLeft className="h-4 w-4" aria-hidden="true" /> Back to Threats
        </Link>

        {error && <p role="alert" className="rounded-lg bg-st-error-bg p-4 text-base text-st-error-ink">{error}</p>}
        {!record && !error && (
          <div className="space-y-4" aria-hidden="true">
            <div className="st-shimmer h-40 rounded-xl" />
            <div className="st-shimmer h-48 rounded-xl" />
          </div>
        )}

        {record && (
          <>
            <header className="flex flex-wrap items-center gap-3">
              <h1 className="sr-only">{record.detected_threat || 'Social visual result'}</h1>
              <span className="rounded-full bg-st-low px-3 py-1 text-sm font-bold text-st-blue-dark">
                {platformLabel(record.platform)}
              </span>
              <span className="text-base text-st-muted">{formatDate(record.created_at)}</span>
            </header>

            {assessment && <ThreatAssessment assessment={assessment} disclaimer={analysis.disclaimer} />}
            {analysis?.classification && <ThreatCategoryCard classification={analysis.classification} />}

            <Section title="The post">
              <p className="whitespace-pre-wrap text-base leading-8 text-st-ink">{record.post_text || 'No post text was saved.'}</p>
              <div className="mt-4 grid gap-3">
                <LinkRow label="Original post" href={record.source_url} />
                {record.embedded_url && !(record.post_text || '').includes(record.embedded_url) && (
                  <LinkRow label="Link in the post" href={record.embedded_url} />
                )}
              </div>
            </Section>

            {evidence.length > 0 && (
              <Section title="Why this was flagged">
                <ul className="space-y-3">
                  {evidence.map((line, index) => (
                    <li key={index} className="flex gap-3 text-base leading-7 text-st-ink">
                      <span className={line.ok ? 'font-bold text-emerald-700' : 'font-bold text-red-700'}>{line.ok ? '✓' : '✕'}</span>
                      <span>{line.text}</span>
                    </li>
                  ))}
                </ul>
              </Section>
            )}

            {analysis?.ocr?.text && (
              <Section title="Text found in the image">
                <p className="whitespace-pre-wrap text-base leading-8 text-st-ink">{analysis.ocr.text}</p>
              </Section>
            )}

            {destination && (
              <Section title="Where the link goes">
                <dl className="space-y-4 text-base">
                  {destination.page_title && (
                    <div>
                      <dt className="text-sm font-semibold text-st-muted">Page title</dt>
                      <dd className="mt-1 text-lg text-st-navy">{destination.page_title}</dd>
                    </div>
                  )}
                  {destination.final_url && (
                    <div>
                      <dt className="text-sm font-semibold text-st-muted">Final page</dt>
                      <dd className="mt-1 break-all text-st-ink">{destination.final_url}</dd>
                    </div>
                  )}
                  {destination.final_domain && (
                    <div>
                      <dt className="text-sm font-semibold text-st-muted">Domain</dt>
                      <dd className="mt-1 text-st-ink">{destination.final_domain}</dd>
                    </div>
                  )}
                </dl>
                {destination.page_text && (
                  <p className="mt-4 whitespace-pre-wrap text-base leading-8 text-st-ink">{destination.page_text}</p>
                )}
              </Section>
            )}

            {!analysis && (
              <p className="rounded-lg bg-white p-4 text-base text-st-muted ring-1 ring-st-container/60">
                This saved record has no analysis details.
              </p>
            )}
          </>
        )}
      </div>
    </div>
  )
}

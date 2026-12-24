import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft } from 'lucide-react'
import HomeHeader from '../../home/components/HomeHeader.jsx'
import ThreatAssessment from '../../social-visual/components/ThreatAssessment.jsx'
import ThreatCategoryCard from '../../social-visual/components/ThreatCategoryCard.jsx'
import { getSocialVisualResult } from '../../social-visual/api/socialVisualApi.js'

function formatDate(value) {
  return new Date(value).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
}

export default function ThreatDetail() {
  const { resultId } = useParams()
  const [record, setRecord] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    getSocialVisualResult(resultId)
      .then((row) => { if (active) setRecord(row) })
      .catch((err) => { if (active) setError(err.message) })
    return () => { active = false }
  }, [resultId])

  const analysis = record?.result

  return (
    <div className="min-h-screen bg-st-surface font-inter text-st-ink">
      <HomeHeader />
      <div className="mx-auto flex w-full max-w-5xl flex-col gap-6 px-4 pb-16 pt-28 lg:px-8">
        <Link to="/threats" className="flex w-fit items-center gap-1 text-sm font-semibold text-st-blue-dark hover:underline">
          <ArrowLeft className="h-4 w-4" aria-hidden="true" /> Back to Threats
        </Link>

        {error && <p role="alert" className="rounded-lg bg-st-error-bg p-4 text-sm text-st-error-ink">{error}</p>}
        {!record && !error && <p className="text-sm text-st-muted">Loading result…</p>}

        {record && (
          <>
            <header className="rounded-xl bg-white p-6 shadow-sm ring-1 ring-st-container/60">
              <p className="text-xs font-bold uppercase tracking-wider text-st-muted">{record.platform} · {formatDate(record.created_at)}</p>
              <h1 className="mt-1 font-manrope text-2xl font-bold text-st-navy">{record.detected_threat || 'Social visual result'}</h1>
              {record.detected_brand && <p className="mt-1 text-sm text-st-muted">Brand: {record.detected_brand}</p>}
              <p className="mt-4 whitespace-pre-wrap text-sm text-st-ink">{record.post_text || 'No post text was saved.'}</p>
              {record.embedded_url && <p className="mt-3 break-all font-mono text-xs text-st-navy">{record.embedded_url}</p>}
              {record.source_url && <p className="mt-1 break-all font-mono text-xs text-st-muted">Source: {record.source_url}</p>}
            </header>

            {analysis?.assessment && <ThreatAssessment assessment={analysis.assessment} disclaimer={analysis.disclaimer} />}
            {analysis?.classification && <ThreatCategoryCard classification={analysis.classification} />}

            {analysis?.ocr?.text && (
              <section className="rounded-xl bg-white p-6 shadow-sm ring-1 ring-st-container/60">
                <h2 className="font-manrope text-lg font-semibold text-st-navy">Text found in the image</h2>
                <p className="mt-2 whitespace-pre-wrap text-sm text-st-ink">{analysis.ocr.text}</p>
              </section>
            )}
          </>
        )}
      </div>
    </div>
  )
}

import { type ReactNode, useEffect, useRef } from 'react'
import { FactsContext } from '../facts-context'
import type { Claim, RoastResponse } from '../types'
import Evidence from './Evidence'
import FixList from './FixList'
import RepoCards from './RepoCards'
import RichText from './RichText'
import ScoreBoard from './ScoreBoard'

const DATE = { day: 'numeric', month: 'long', year: 'numeric' } as const

function Claims({ title, claims, className }: {
  title: string
  claims: Claim[]
  className: string
}) {
  if (claims.length === 0) return null
  return (
    <section>
      <h3>{title}</h3>
      <ul className={className}>
        {claims.map((claim, index) => (
          <li key={index}>
            <p>
              <RichText text={claim.text} />
            </p>
            <Evidence factIds={claim.fact_ids} />
          </li>
        ))}
      </ul>
    </section>
  )
}

interface Props {
  result: RoastResponse
  /** Just written on this page, so bring it into view. */
  isNew?: boolean
  /** Shown below the title, such as the share link. */
  actions?: ReactNode
}

export default function ResultView({ result, isNew = false, actions }: Props) {
  const { signals, scores, facts, roast, tone, model } = result
  const heading = useRef<HTMLHeadingElement>(null)

  // Scroll to a new result, and move keyboard and screen reader users to it.
  useEffect(() => {
    if (!isNew) return
    heading.current?.focus({ preventScroll: true })
    heading.current?.scrollIntoView?.()
  }, [result, isNew])

  return (
    <FactsContext value={facts}>
      <article className="result">
        <h2 ref={heading} tabIndex={-1}>
          The {tone} review of <code>{signals.profile.login}</code>
        </h2>
        {actions}
        <ScoreBoard scores={scores} />
        <Claims title="The roast" claims={roast.roast} className="claims roast-lines" />
        <Claims
          title="What a recruiter notices in 30 seconds"
          claims={roast.recruiter_view}
          className="claims"
        />
        {roast.fixes.length > 0 && <FixList fixes={roast.fixes} />}
        {signals.repos.length > 0 && (
          <RepoCards repos={signals.repos} feedback={roast.repo_feedback} />
        )}
        <p className="note">
          Written on {new Date(result.created_at).toLocaleDateString(undefined, DATE)} by {model},
          using {facts.length} facts from public GitHub data. Claims that don't match the facts
          are removed, but wording can still miss, so check the evidence.
        </p>
      </article>
    </FactsContext>
  )
}

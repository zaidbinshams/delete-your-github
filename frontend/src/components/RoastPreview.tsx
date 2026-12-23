import { useEffect, useRef } from 'react'
import type { RoastResponse } from '../types'
import RichText from './RichText'

export default function RoastPreview({ result }: { result: RoastResponse }) {
  const heading = useRef<HTMLHeadingElement>(null)

  // Move keyboard and screen reader users to the result once it appears.
  useEffect(() => heading.current?.focus(), [result])

  return (
    <section className="preview">
      <h2 ref={heading} tabIndex={-1}>
        {result.signals.profile.login} scores {result.scores.overall ?? '?'} out of 100
      </h2>
      <ul>
        {result.roast.roast.map((claim) => (
          <li key={claim.text}>
            <RichText text={claim.text} />
          </li>
        ))}
      </ul>
    </section>
  )
}

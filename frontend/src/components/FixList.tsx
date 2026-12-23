import { useState } from 'react'
import type { Fix } from '../types'
import Evidence from './Evidence'
import RichText from './RichText'

const EFFORT: Record<Fix['effort'], string> = {
  quick: 'Under an hour',
  medium: 'An afternoon',
  large: 'A longer project',
}

export default function FixList({ fixes }: { fixes: Fix[] }) {
  const [done, setDone] = useState<number[]>([])

  function toggle(index: number) {
    setDone(done.includes(index) ? done.filter((i) => i !== index) : [...done, index])
  }

  return (
    <section>
      <div className="section-heading">
        <h3>Fix these first</h3>
        <span className="muted">
          {done.length} of {fixes.length} done
        </span>
      </div>
      <ol className="fixes">
        {fixes.map((fix, index) => (
          <li key={index} className={done.includes(index) ? 'fix done' : 'fix'}>
            <label>
              <input
                type="checkbox"
                checked={done.includes(index)}
                onChange={() => toggle(index)}
              />
              <span className="fix-title">
                <RichText text={fix.title} />
              </span>
              <span className="effort">{EFFORT[fix.effort]}</span>
            </label>
            <div className="fix-body">
              <p>
                <RichText text={fix.reason} />
              </p>
              <p className="muted">
                <RichText text={fix.steps} />
              </p>
              <Evidence factIds={fix.fact_ids} />
            </div>
          </li>
        ))}
      </ol>
    </section>
  )
}

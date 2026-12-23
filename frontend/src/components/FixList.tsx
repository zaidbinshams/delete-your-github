import { useState } from 'react'
import type { Fix } from '../types'
import Evidence from './Evidence'
import RichText from './RichText'

const EFFORT: Record<Fix['effort'], string> = {
  quick: 'Under an hour',
  medium: 'An afternoon',
  large: 'A longer project',
}

/** Adds `index` to the list, or removes it if it is already there. */
function toggle(list: number[], index: number): number[] {
  return list.includes(index) ? list.filter((item) => item !== index) : [...list, index]
}

export default function FixList({ fixes }: { fixes: Fix[] }) {
  const [done, setDone] = useState<number[]>([])
  const [open, setOpen] = useState<number[]>([])
  const allOpen = open.length === fixes.length

  return (
    <section>
      <div className="section-heading">
        <h3>Fix these first</h3>
        <span className="muted">
          {done.length} of {fixes.length} done
        </span>
        <button
          type="button"
          className="link-button"
          onClick={() => setOpen(allOpen ? [] : fixes.map((_, index) => index))}
        >
          {allOpen ? 'Close all' : 'Open all'}
        </button>
      </div>
      <ol className="fixes">
        {fixes.map((fix, index) => {
          const isOpen = open.includes(index)
          const titleId = `fix-title-${index}`
          return (
            <li key={index} className={done.includes(index) ? 'fix done' : 'fix'}>
              <div className="fix-row">
                <input
                  type="checkbox"
                  aria-labelledby={titleId}
                  checked={done.includes(index)}
                  onChange={() => setDone(toggle(done, index))}
                />
                <button
                  type="button"
                  className="fix-toggle"
                  aria-expanded={isOpen}
                  aria-controls={`fix-body-${index}`}
                  onClick={() => setOpen(toggle(open, index))}
                >
                  <span id={titleId} className="fix-title">
                    <RichText text={fix.title} />
                  </span>
                  <span className="effort">{EFFORT[fix.effort]}</span>
                  <span className="how">{isOpen ? 'Close' : 'How'}</span>
                </button>
              </div>
              <div id={`fix-body-${index}`} className="fix-body" hidden={!isOpen}>
                <p>
                  <RichText text={fix.reason} />
                </p>
                <p className="muted">
                  <RichText text={fix.steps} />
                </p>
                <Evidence factIds={fix.fact_ids} />
              </div>
            </li>
          )
        })}
      </ol>
    </section>
  )
}

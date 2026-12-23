import type { CategoryScore, RoastResponse } from '../types'

const SQUARES = 10
const SHADES = 4

/** Ten squares like GitHub's contribution graph. A part-filled one gets a lighter shade. */
function Squares({ score }: { score: number }) {
  return (
    <span className="squares" aria-hidden="true">
      {Array.from({ length: SQUARES }, (_, index) => {
        const filled = Math.min(Math.max(score / SQUARES - index, 0), 1)
        return <span key={index} data-shade={Math.ceil(filled * SHADES)} />
      })}
    </span>
  )
}

function Category({ category }: { category: CategoryScore }) {
  return (
    <details className="category">
      <summary>
        <span className="category-label">{category.label}</span>
        {category.score === null ? (
          <span className="squares-unknown">Not enough data</span>
        ) : (
          <Squares score={category.score} />
        )}
        <span className="category-score">{category.score ?? '–'}</span>
      </summary>
      <ul>
        {category.checks.map((check) => (
          <li key={check.id}>
            <span>
              <strong>{check.label}</strong> {check.detail}
            </span>
            <span className="points">
              {check.points === null ? 'not counted' : `${check.points} / ${check.max_points}`}
            </span>
          </li>
        ))}
      </ul>
    </details>
  )
}

export default function ScoreBoard({ scores }: { scores: RoastResponse['scores'] }) {
  return (
    <section className="scoreboard" aria-label="Scores">
      <p className="overall">
        <span className="overall-number">{scores.overall ?? '–'}</span>
        <span className="muted">out of 100</span>
      </p>
      <div>
        {scores.categories.map((category) => (
          <Category key={category.id} category={category} />
        ))}
        <p className="note">
          Calculated by fixed rules, not by AI. Open a row to see where the points went.
        </p>
      </div>
    </section>
  )
}

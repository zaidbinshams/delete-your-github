import { useContext } from 'react'
import { FactsContext } from '../facts-context'

/** A toggle that lists the facts a claim is based on. */
export default function Evidence({ factIds }: { factIds: string[] }) {
  const facts = useContext(FactsContext).filter((fact) => factIds.includes(fact.id))
  if (facts.length === 0) return null
  return (
    <details className="evidence">
      <summary>Evidence</summary>
      <ul>
        {facts.map((fact) => (
          <li key={fact.id}>{fact.text}</li>
        ))}
      </ul>
    </details>
  )
}

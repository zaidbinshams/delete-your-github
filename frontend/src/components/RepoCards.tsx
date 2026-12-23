import type { RepoFeedback, RepoSignals } from '../types'
import Evidence from './Evidence'
import RichText from './RichText'

type Answer = boolean | null

const MARKS = { yes: '✓', no: '✗', unknown: '?' }

/** One line such as "✓ Tests". The words for screen readers don't rely on the mark. */
function Signal({ label, value }: { label: string; value: Answer }) {
  const answer = value === null ? 'unknown' : value ? 'yes' : 'no'
  return (
    <li data-answer={answer}>
      <span aria-hidden="true">{MARKS[answer]}</span> {label}
      <span className="sr-only">: {answer}</span>
    </li>
  )
}

function RepoCard({ repo, feedback }: { repo: RepoSignals; feedback?: RepoFeedback }) {
  const hasReadme = repo.readme_status === 'unknown' ? null : repo.readme_status === 'found'
  const facts = [
    repo.languages?.[0],
    repo.stars > 0 && `${repo.stars.toLocaleString()} ${repo.stars === 1 ? 'star' : 'stars'}`,
    repo.last_commit &&
      `last commit ${new Date(repo.last_commit).toLocaleDateString(undefined, {
        month: 'short',
        year: 'numeric',
        timeZone: 'UTC',
      })}`,
    repo.archived && 'archived',
  ].filter(Boolean)

  return (
    <li className="repo">
      <h4>
        <a href={repo.html_url} target="_blank" rel="noreferrer">
          {repo.name}
        </a>
      </h4>
      <p className="repo-facts">{facts.join(' · ')}</p>
      {feedback && (
        <div>
          <p>
            <RichText text={feedback.text} />
          </p>
          <Evidence factIds={feedback.fact_ids} />
        </div>
      )}
      {repo.is_empty ? (
        <p className="muted">This repo is empty.</p>
      ) : (
        <ul className="signals">
          <Signal label="README" value={hasReadme} />
          <Signal label="Tests" value={repo.has_tests} />
          <Signal label="CI" value={repo.has_ci} />
          <Signal label="License" value={repo.has_license} />
        </ul>
      )}
      {repo.live_link && (
        <a className="live-link" href={repo.live_link} target="_blank" rel="noreferrer">
          Open live site
        </a>
      )}
    </li>
  )
}

interface Props {
  repos: RepoSignals[]
  feedback: RepoFeedback[]
}

export default function RepoCards({ repos, feedback }: Props) {
  const feedbackFor = new Map(feedback.map((item) => [item.repo, item]))
  // Repos with written feedback come first; the rest keep their order.
  const sorted = [...repos].sort(
    (a, b) => Number(feedbackFor.has(b.name)) - Number(feedbackFor.has(a.name)),
  )
  return (
    <section>
      <h3>Repo by repo</h3>
      <ul className="repos">
        {sorted.map((repo) => (
          <RepoCard key={repo.name} repo={repo} feedback={feedbackFor.get(repo.name)} />
        ))}
      </ul>
    </section>
  )
}

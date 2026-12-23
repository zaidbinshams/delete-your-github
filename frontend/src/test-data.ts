import type { RepoSignals, RoastResponse } from './types'

export const REPO: RepoSignals = {
  name: 'todo-app',
  html_url: 'https://github.com/sam/todo-app',
  stars: 1200,
  archived: false,
  languages: ['TypeScript', 'CSS'],
  is_empty: false,
  readme_status: 'found',
  has_tests: false,
  has_ci: true,
  has_license: null,
  live_link: 'https://todo.example',
  last_commit: '2024-03-31T23:30:00Z',
}

/** A small but complete API answer. */
export const RESULT: RoastResponse = {
  tone: 'honest',
  signals: {
    profile: { login: 'sam' },
    repos: [{ ...REPO, name: 'notes', live_link: null }, REPO],
  },
  scores: {
    overall: 42,
    categories: [
      {
        id: 'tech_signal',
        label: 'Tech signal',
        weight: 15,
        score: 37,
        checks: [
          {
            id: 'tests',
            label: 'Tests',
            points: 0,
            max_points: 40,
            detail: '0 of 2 checked repos have test files',
          },
          {
            id: 'license',
            label: 'Licenses',
            points: null,
            max_points: 20,
            detail: 'Could not be checked',
          },
        ],
      },
      { id: 'readme_quality', label: 'README quality', weight: 25, score: null, checks: [] },
    ],
  },
  facts: [
    { id: 'F1', text: 'No bio' },
    { id: 'F2', text: 'todo-app has no test files' },
  ],
  roast: {
    recruiter_view: [{ text: 'There is no bio.', fact_ids: ['F1'] }],
    roast: [{ text: '`todo-app` has no tests, just vibes.', fact_ids: ['F2'] }],
    fixes: [
      {
        title: 'Write a bio',
        reason: 'There is none.',
        steps: 'Say what you build.',
        effort: 'quick',
        repo: null,
        fact_ids: ['F1'],
      },
      {
        title: 'Add tests',
        reason: 'There are none.',
        steps: 'Start small.',
        effort: 'medium',
        repo: 'todo-app',
        fact_ids: ['F2'],
      },
    ],
    repo_feedback: [{ repo: 'todo-app', text: 'Popular, but untested.', fact_ids: ['F2'] }],
  },
  model: 'test-model',
  created_at: '2026-01-01T12:00:00Z',
  share_id: 'abc123',
  is_cached: false,
}

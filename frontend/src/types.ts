// These mirror the Pydantic models in backend/app/models.py.

export type Tone = 'gentle' | 'honest' | 'savage' | 'recruiter'

export interface Claim {
  text: string
  fact_ids: string[]
}

export interface Fix {
  title: string
  reason: string
  steps: string
  effort: 'quick' | 'medium' | 'large'
  repo: string | null
  fact_ids: string[]
}

export interface RepoFeedback extends Claim {
  repo: string
}

export interface Roast {
  recruiter_view: Claim[]
  roast: Claim[]
  fixes: Fix[]
  repo_feedback: RepoFeedback[]
}

/** One checkable statement about the profile. Claims refer to these by id. */
export interface Fact {
  id: string
  text: string
}

/** For every `boolean | null`, null means "unknown", not "no". */
export interface RepoSignals {
  name: string
  html_url: string
  stars: number
  archived: boolean
  languages: string[] | null
  is_empty: boolean | null
  readme_status: 'found' | 'missing' | 'unknown'
  has_tests: boolean | null
  has_ci: boolean | null
  has_license: boolean | null
  live_link: string | null
  last_commit: string | null
}

export interface Check {
  id: string
  label: string
  points: number | null
  max_points: number
  detail: string
}

export interface CategoryScore {
  id: string
  label: string
  weight: number
  score: number | null
  checks: Check[]
}

export interface RoastResponse {
  tone: Tone
  signals: { profile: { login: string }; repos: RepoSignals[] }
  scores: { overall: number | null; categories: CategoryScore[] }
  facts: Fact[]
  roast: Roast
  model: string
  created_at: string
  /** null if the result could not be saved, so there is nothing to share. */
  share_id: string | null
  /** True for a saved result, false for one that was just written. */
  is_cached: boolean
}

export type ErrorCode =
  | 'invalid_username'
  | 'user_not_found'
  | 'not_a_user'
  | 'github_rate_limited'
  | 'github_unavailable'
  | 'ai_quota_reached'
  | 'ai_unavailable'
  | 'too_many_requests'
  | 'roast_not_found'
  | 'storage_unavailable'
  // Sent by functions/api instead of the backend.
  | 'region_blocked'
  // Also set by the frontend itself.
  | 'network'
  | 'unknown'

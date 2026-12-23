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

export interface RoastResponse {
  tone: Tone
  signals: { profile: { login: string } }
  scores: { overall: number | null }
  roast: Roast
  model: string
  created_at: string
}

export type ErrorCode =
  | 'invalid_username'
  | 'user_not_found'
  | 'not_a_user'
  | 'github_rate_limited'
  | 'github_unavailable'
  | 'ai_quota_reached'
  | 'ai_unavailable'
  // These two are set by the frontend, not sent by the API.
  | 'network'
  | 'unknown'

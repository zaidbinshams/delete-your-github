import type { ReactNode } from 'react'
import { Link } from 'react-router'
import PrivacyNote from './PrivacyNote'
import Wall from './Wall'

/** What every page has in common: the wall, the title and the footer. */
export default function Layout({ children }: { children: ReactNode }) {
  return (
    <>
      <Wall />
      <main>
        <header>
          <h1>
            <Link to="/">Delete Your GitHub</Link>
          </h1>
          <p>
            Or fix it. Get your public profile reviewed the way a recruiter would: a roast backed
            by evidence, then what to do about it.
          </p>
        </header>
        {children}
        <footer>
          <p>
            Reads public data only and never asks you to sign in. Nothing gets deleted. Not
            affiliated with GitHub.
          </p>
          <PrivacyNote />
        </footer>
      </main>
    </>
  )
}

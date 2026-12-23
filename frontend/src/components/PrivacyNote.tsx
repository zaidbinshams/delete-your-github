export default function PrivacyNote() {
  return (
    <details className="privacy">
      <summary>Privacy and limits</summary>
      <ul>
        <li>
          Only public GitHub data is read. The username you enter is used to look it up, and
          you never sign in.
        </li>
        <li>
          Facts about the profile, including its bio and repo descriptions, go to Google's
          Gemini API to write the review. The name, location, website and any email addresses
          in those texts are left out.
        </li>
        <li>
          This demo uses Gemini's free tier. Google may use what is sent, and the answers, to
          improve its products, and people at Google may read them.
        </li>
        <li>
          Google's terms don't allow this free tier to be offered in the EEA, Switzerland or
          the UK, so visitors from there are turned away. You must be 18 or older.
        </li>
        <li>
          The hosts, Cloudflare and Render, process your IP address to deliver the site.
          To limit new roasts per visitor, the server also remembers it for up to an hour, in
          memory only.
        </li>
        <li>
          Each result is saved with its public profile data, so that its link keeps working.
          Only people with the link can find it, and search engines are asked to ignore it. To
          have results about you removed, open an{' '}
          <a href="https://github.com/zaidbinshams/delete-your-github/issues">issue on GitHub</a>.
        </li>
      </ul>
    </details>
  )
}

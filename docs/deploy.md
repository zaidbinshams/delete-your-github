# Deploying for free

```
visitor → Cloudflare Pages (the website, plus functions/api: region check)
              → Render (the backend in Docker) → GitHub API, Gemini API and Turso (saved results)
```

Both redeploy on every push to `main`. Neither needs a payment card.

**Good to know**

- Render's free server sleeps after 15 minutes without visitors and takes about a minute to wake.
- Use separate GitHub and Gemini keys for the demo, so you can revoke them without breaking your
  local setup. GitHub counts its limit per account, so both GitHub tokens share it. Gemini counts
  per project, so a separate project gives the demo its own quota.
- On the free tier, `gemini-helium` allows 20 requests a day. After that the Flash-Lite models take
  over automatically. Saved reviews are reused for 24 hours and use none of this.
- Keep billing **off** for the demo's Gemini project. It then can't cost money.

## 1. Create the keys

1. **GitHub:** create a [fine-grained token](https://github.com/settings/personal-access-tokens/new) with
   "Public repositories" access and no other permissions.
2. **Gemini:** create a new project and key in [Google AI Studio](https://aistudio.google.com/apikey).
3. **Proxy secret:** a random password shared by Cloudflare and Render. Create one with:

   ```bash
   python3 -c "import secrets; print(secrets.token_urlsafe(32))"
   ```

4. **Turso:** in the [Turso dashboard](https://app.turso.tech), create a database in the region closest
   to your Render server. Copy its URL (it starts with `libsql://`) and create a token for it with
   read and write access. Choose a token that doesn't expire, or note the date: once it expires,
   results are no longer saved. The app creates its own table on first use.

Paste these straight into the dashboards below. They never go into the repo.

## 2. Backend on Render

1. **New → Web Service**, then choose this repo.
2. Settings:

   | Setting | Value |
   | --- | --- |
   | Language | Docker |
   | Branch | `main` |
   | Root Directory | `backend` |
   | Instance type | Free |
   | Health Check Path | `/api/health` |
   | Auto-Deploy | After CI checks pass |

3. Environment variables:

   | Name | Value |
   | --- | --- |
   | `GEMINI_API_KEY` | the demo's Gemini key |
   | `GITHUB_TOKEN` | the demo's GitHub token |
   | `PROXY_SECRET` | the proxy secret |
   | `TURSO_DATABASE_URL` | the database URL |
   | `TURSO_AUTH_TOKEN` | the database token |

4. Create the service. When it is live, check these two addresses:
   - `https://<service>.onrender.com/api/health` shows `{"status":"ok"}`
   - `https://<service>.onrender.com/api/signals/octocat` shows `"code":"forbidden"`. That is right:
     only the website may use the API.

## 3. Website on Cloudflare Pages

1. **Workers & Pages → Create → Pages → Connect to Git**, then choose this repo.
2. Settings:

   | Setting | Value |
   | --- | --- |
   | Project name | becomes `<name>.pages.dev` |
   | Production branch | `main` |
   | Framework preset | None |
   | Build command | `npm ci && npm run build` |
   | Build output directory | `dist` |
   | Root directory (advanced) | `frontend` |

3. Variables and secrets, for Production:

   | Name | Type | Value |
   | --- | --- | --- |
   | `NODE_VERSION` | Text | `24` |
   | `BACKEND_URL` | Text | `https://<service>.onrender.com` |
   | `PROXY_SECRET` | Secret | the same proxy secret as on Render |

4. Save and deploy. After changing a variable later, redeploy for it to take effect.

## 4. Check the live site

1. Open `https://<name>.pages.dev/api/health`. After a quiet period, give it a minute.
2. Roast `octocat` on the website.
3. Copy the review's link and open it in a private window.
4. If you have a VPN, connect through Germany and try again. You should see "Not available in your
   region".

## When something is wrong

| You see | Likely cause |
| --- | --- |
| "Please use the website." on the website itself | `PROXY_SECRET` differs between Render and Cloudflare |
| "Can't reach the server" | The backend is waking up, or `BACKEND_URL` is wrong |
| The page loads but `/api/health` shows the website | The root directory isn't `frontend`, so `functions/` wasn't found |
| "This review could not be saved" | The Turso URL or token is missing, wrong or expired. Render's log says which |
| "Not available in your region" for everyone | Cloudflare isn't reporting a country. Check for a VPN or Tor first |

## Removing someone's results

Put the Turso URL and token in `backend/.env` for a moment, then run this from `backend/`:

```bash
.venv/bin/python -m scripts.delete_roasts <username>
```

Take them out again afterwards, so that local roasts go back to being saved in `backend/local.db`.

## Trying the production setup on your computer

Unit tests cover the region check. To run the real container:

```bash
docker build -t delete-your-github backend
```

```bash
docker run --rm -p 8000:8000 --env-file backend/.env delete-your-github
```

# Publish & ArgosX checklist

The repository is self-contained. Publishing is optional but recommended for judging and for the ArgosX **Most Secure Build** award.

## 1. Create the public repository and push

```powershell
cd "C:\Users\HP\Documents\Default Project\dev"
gh repo create creepwatch --public --source . --remote origin --push
```

(If git is not initialised yet, run `git init`, `git add .`, `git commit -m "CreepWatch: from millimetres to lead time"`, then `gh repo create creepwatch --public --source . --remote origin --push`.)

Verify that `data/raw/` contains only the five CC BY 4.0 Mendeley workbooks and that `.gitignore` excluded `artifacts/cache/`.

## 2. Deploy the static site

The site is plain static files in `site/` and needs no server. Two easy options:

### Cloudflare Pages (recommended — honours `site/_headers`)

```powershell
npx wrangler login
npx wrangler pages deploy site --project-name creepwatch
```

Wrangler prints the live `https://…pages.dev` URL. `site/_headers` sets CSP, HSTS, X-Content-Type-Options, X-Frame-Options, Referrer-Policy, Permissions-Policy, COOP and CORP. The CSP is also in `index.html` as a meta fallback for hosts that ignore `_headers`.

### GitHub Pages

Create `.github/workflows/pages.yml` that uploads `site/` as the Pages artifact and deploy via `actions/deploy-pages@v4`. (Or serve `site/` from any static host; `site/_headers` works on Netlify/Cloudflare Pages.)

### Smoke test the live URL

- Open the URL in a private window. The Replay workspace loads with the two charts drawn and the icon tab strip (`Replay`, `Validation`, `Method`) working.
- Click **Validation**: the Brumadinho lead table must show **P1 56 days**, **P6 51 days**, **P3 8 days**; the calibration and importance charts render.
- Browser console should be clean; no requests should go to third-party domains.
- Check the response headers include `content-security-policy`, `x-content-type-options: nosniff`, `referrer-policy: no-referrer`.

## 3. ArgosX — Most Secure Build

ArgosX Pro scans take 60–90 minutes and **must start before submissions close** (26 Dec 2026, 10:00 GMT+2). Start at least a day early.

1. Create one team account on the ArgosX team page.
2. Paste the live site URL; run a **Deep scan** first and fix anything it reports.
3. Run a **Pro scan** (free codes for teams with `GIL-COMPSCI26`) and tick **“enter my app on the leaderboard”**.
4. Wait for the Pro scan to finish; confirm the entry appears on the leaderboard.
5. Do not scan anything except this site; it is a static site with no login or user data.

## 4. Devpost submission fields

- **Repository:** `https://github.com/the-dezeray/creepwatch`
- **Live demo:** `https://<project>.pages.dev`
- **Video:** upload the 2–3 minute screen recording following `docs/PITCH_SCRIPT.md`; set visibility to public/unlisted as allowed.
- **Submission copy:** paste from `docs/DEVPOST.md`; replace the placeholder links.
- **Thumbnail / gallery:** use `docs/screenshots/01-hero.png`, `02-replay.png`, `03-backtest.png`, `04-method.png`, `05-confirmed-warning.png`, `06-mobile.png`.
- **Built with:** Python, scikit-learn, pandas, numpy, openpyxl, Chart.js, Lucide icons, JavaScript, HTML/CSS, pytest.

## 5. Final pre-submit check

- [ ] `python -m pytest -q` passes locally.
- [ ] `python -m creepwatch run` reproduces the numbers in `docs/RESULTS.md`.
- [ ] Devpost form has all required fields: title, description, source link, demo/video, technologies, challenges & accomplishments.
- [ ] Credits: Grebby et al. (2020) DOI 10.17632/pf9x7375vd.1 (CC BY 4.0); paper DOI 10.1038/s43247-020-00079-2.
- [ ] Submit with buffer before 10:00 GMT+2 on 26 December 2026.

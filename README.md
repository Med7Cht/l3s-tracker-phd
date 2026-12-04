# L3S PhD Notifier

Tracks [L3S internships](https://l3s.tn/internships) (PhD only) and emails a status report.

- Checks the public API: `https://l3s.tn/api/stages`
- Detects **new available PhDs** (`niveau=phd`, `statut=available`)
- Reports for each PhD: **status**, **student defined (Yes/No + name)**, **cotutelle (Yes/No)**, supervisors, URL
- Runs on **GitHub Actions** (no PC needs to stay on), like `nouvelair-flight-notifier`

## GitHub Actions setup (same pattern as nouvelair-flight-notifier)

### 1) Add secret
Repo: https://github.com/Med7Cht/l3s-tracker-phd

**Settings -> Secrets and variables -> Actions -> New repository secret**

- `RESEND_API_KEY` = your Resend API key (`re_...`)

(Email recipient is already set to `mohamed.chtourouuu@gmail.com` in the workflow; you can override with `NOTIFY_TO`/`EMAIL_TO` secret.)

### 2) Run
**Actions -> L3S PhD notifier -> Run workflow** (sends a status email immediately).  
Pushes to `main`/`master` also trigger a forced status email.

### 3) Schedule
Workflow starts daily at **11:00 UTC** (12:00 Tunisia) and sleeps a **random 0-180 min** so the real check happens between **12:00-15:00 Tunisia time**.

## Local (optional)

```powershell
Copy-Item .env.example .env
notepad .env   # set RESEND_API_KEY or SMTP_*
python .\check_l3s_phds.py --init-state
python .\check_l3s_phds.py --dry-run
python .\check_l3s_phds.py --force-notify
```

Windows local scheduler (random 12:00-15:00): `.\install_schedule.ps1`

## Files
- `check_l3s_phds.py` - checker + email report
- `.github/workflows/notify.yml` - scheduled/manual/push workflow
- `state/` - local cache (gitignored); on Actions state is cached

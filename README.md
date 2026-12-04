# L3S PhD Notifier

Checks [L3S internships](https://l3s.tn/internships) daily and emails you when:
- a new **PhD** is added, or
- any PhD has **PhD student: not defined** (empty `etudiants` in the API).

It uses the public API: `https://l3s.tn/api/stages`.

## How it works

- `check_l3s_phds.py` fetches all stages, keeps PhDs (`niveau == "phd"`), and compares against `state/state.json`.
- Notification triggers:
  - a PhD ID not seen before (new PhD added)
  - a PhD with no `etudiants` entry (student not defined)
- "Student not defined" alerts are sent once per PhD until it becomes defined; if it becomes undefined again later, it alerts again.

## GitHub Actions (recommended)

This repo includes `.github/workflows/notify.yml`.

- Runs daily at **11:00 UTC** (12:00 Tunisia time, UTC+1).
- Applies a **random delay of 0-180 minutes** before checking, so the actual request lands randomly between **12:00 and 15:00** (Tunisia time).
- Uses Actions cache to persist `state/` between runs.

### Required repository secrets

Add these in GitHub: `Settings -> Secrets and variables -> Actions -> New repository secret`

- `SMTP_HOST` (e.g. `smtp.gmail.com`)
- `SMTP_PORT` (e.g. `587`)
- `SMTP_USER`
- `SMTP_PASSWORD` (Gmail App Password recommended)
- `SMTP_STARTTLS` (`true`)
- `NOTIFY_TO` (recipient email, comma-separated supported)
- `NOTIFY_FROM` (optional, defaults to `SMTP_USER`)
- `SUBJECT_PREFIX` (optional, e.g. `[L3S PhD Notifier]`)

### First run

After pushing and adding secrets:
1. Run the workflow manually once (`Actions -> L3S PhD notifier -> Run workflow`) to create the initial state.
2. After that it runs automatically on schedule.

## Local run / Windows Task Scheduler

You can also run it locally.

```powershell
Copy-Item .env.example .env
notepad .env
python .\check_l3s_phds.py --init-state
python .\check_l3s_phds.py --dry-run
```

Install a local daily randomized task (12:00 + random delay up to 180 min):
```powershell
.\install_schedule.ps1
```

Remove:
```powershell
.\uninstall_schedule.ps1
```

## Files

- `check_l3s_phds.py` - main checker/notifier
- `.github/workflows/notify.yml` - GitHub Actions scheduled notifier (randomized window)
- `.github/workflows/ci.yml` - syntax/dry-run CI
- `install_schedule.ps1` / `uninstall_schedule.ps1` - local Windows Task Scheduler setup
- `.env.example` - config template
- `state/state.json` - seen/notified state (local/cache)

## Manual test

```powershell
python .\check_l3s_phds.py --force-notify
```

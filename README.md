# L3S PhD Notifier

Checks [L3S internships](https://l3s.tn/internships) daily and emails you when:
- a new **PhD** is added, or
- any PhD has **PhD student: not defined** (empty `etudiants` in the API).

It uses the public API: `https://l3s.tn/api/stages`.

## Setup

1. **Python**: Python 3.10+ installed (you already have Python).
2. **Configure email**:
   ```powershell
   Copy-Item .env.example .env
   notepad .env
   ```
   Fill SMTP settings. For Gmail, use an [App Password](https://support.google.com/accounts/answer/185833) (not your normal password).
3. **Install dependencies**: none (stdlib only).
4. **Initialize state** (prevents first-run flood of "new" alerts):
   ```powershell
   python .\check_l3s_phds.py --init-state
   ```
5. **Test**:
   ```powershell
   python .\check_l3s_phds.py --dry-run
   python .\check_l3s_phds.py --force-notify
   ```

## Run daily (Windows Task Scheduler, randomized 12:00-15:00)

Use the included script. It schedules a daily run at **12:00** with a **random delay up to 180 minutes**, so the actual check happens at a random time between 12:00 and 15:00.

```powershell
.\install_schedule.ps1
```

Optional custom window:
```powershell
.\install_schedule.ps1 -TaskName "L3S PhD Notifier" -StartTime "12:00" -RandomWindowMinutes 180
```

Remove:
```powershell
.\uninstall_schedule.ps1
```

## Files

- `check_l3s_phds.py` - main checker/notifier
- `install_schedule.ps1` - installs daily randomized Task Scheduler job
- `uninstall_schedule.ps1` - removes the scheduled task
- `.env` - your secrets/config (create from `.env.example`, not committed)
- `state/state.json` - seen PhD IDs and notified undefined IDs
- `state/notifier.log` - run log

## Notes

- "PhD student not defined" means the PhD entry has no student in `etudiants`.
- Undefined-student notifications are sent once per PhD until it becomes defined; if it becomes undefined again later, it will notify again.
- Use `--dry-run` to inspect without sending/updating state.

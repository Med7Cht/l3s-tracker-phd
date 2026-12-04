#!/usr/bin/env python3
import argparse
import json
import os
import smtplib
import ssl
import sys
import urllib.request
from datetime import datetime, timezone
from email.message import EmailMessage
from pathlib import Path

API_URL = "https://l3s.tn/api/stages"
PAGE_URL = "https://l3s.tn/internships"
BASE_DIR = Path(__file__).resolve().parent
STATE_DIR = BASE_DIR / "state"
STATE_FILE = STATE_DIR / "state.json"
LOG_FILE = STATE_DIR / "notifier.log"


def log(msg: str) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().astimezone().isoformat(timespec="seconds")
    line = f"[{ts}] {msg}"
    print(line)
    with LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        os.environ.setdefault(k, v)


def fetch_stages() -> list[dict]:
    req = urllib.request.Request(API_URL, headers={"User-Agent": "l3s-phd-notifier/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def student_names(item: dict) -> list[str]:
    names = []
    for e in item.get("etudiants") or []:
        user = e.get("user") or {}
        name = f"{user.get('first_name','') or ''} {user.get('last_name','') or ''}".strip()
        if name:
            names.append(name)
    return names


def is_phd(item: dict) -> bool:
    return str(item.get("niveau", "")).lower() == "phd"


def phd_student_defined(item: dict) -> bool:
    # Treat as defined if there is any student entry with a name.
    return len(student_names(item)) > 0


def load_state() -> dict:
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {"seen_phd_ids": [], "initialized": False}


def save_state(state: dict) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")


def format_item(item: dict) -> str:
    names = student_names(item)
    student_str = ", ".join(names) if names else "NOT DEFINED"
    title = item.get("intitule_en") or item.get("intitule_fr") or "(no title)"
    status = item.get("statut_label") or item.get("statut") or "?"
    url = f"https://l3s.tn/internships/{item.get('id')}"
    supervisors = []
    for e in (item.get("encadrants") or []) + (item.get("co_encadrants") or []):
        u = e.get("user") or {}
        n = f"{u.get('first_name','') or ''} {u.get('last_name','') or ''}".strip()
        if n:
            supervisors.append(n)
    sup_str = ", ".join(supervisors) if supervisors else "N/A"
    return (
        f"- {title}\n"
        f"  Status: {status}\n"
        f"  PhD student: {student_str}\n"
        f"  Supervisors: {sup_str}\n"
        f"  URL: {url}\n"
        f"  ID: {item.get('id')}"
    )


def build_email(new_items: list[dict], undefined_items: list[dict]) -> tuple[str, str]:
    lines = [
        "L3S PhD notifier found matching updates.",
        f"Checked: {PAGE_URL}",
        f"Time: {datetime.now().astimezone().isoformat(timespec='seconds')}",
        "",
    ]
    if new_items:
        lines.append(f"New PhD(s) added ({len(new_items)}):")
        for item in new_items:
            lines.append(format_item(item))
            lines.append("")
    if undefined_items:
        lines.append(f"PhD(s) with student not defined ({len(undefined_items)}):")
        for item in undefined_items:
            lines.append(format_item(item))
            lines.append("")
    body = "\n".join(lines).rstrip() + "\n"

    parts = []
    if new_items:
        parts.append(f"{len(new_items)} new")
    if undefined_items:
        parts.append(f"{len(undefined_items)} without student")
    subject = f"L3S PhD update: {', '.join(parts)}"
    return subject, body


def send_email(subject: str, body: str) -> None:
    host = os.environ.get("SMTP_HOST", "").strip()
    port = int(os.environ.get("SMTP_PORT", "587"))
    user = os.environ.get("SMTP_USER", "").strip()
    password = os.environ.get("SMTP_PASSWORD", "")
    starttls = os.environ.get("SMTP_STARTTLS", "true").lower() in {"1", "true", "yes"}
    to_raw = os.environ.get("NOTIFY_TO", "").strip()
    from_addr = os.environ.get("NOTIFY_FROM", "").strip() or user
    prefix = os.environ.get("SUBJECT_PREFIX", "").strip()

    if not host or not user or not password or not to_raw:
        raise RuntimeError("Missing SMTP config. Set SMTP_HOST, SMTP_USER, SMTP_PASSWORD, NOTIFY_TO in .env")

    recipients = [x.strip() for x in to_raw.split(",") if x.strip()]
    msg = EmailMessage()
    msg["Subject"] = f"{prefix} {subject}".strip() if prefix else subject
    msg["From"] = from_addr
    msg["To"] = ", ".join(recipients)
    msg.set_content(body)

    context = ssl.create_default_context()
    with smtplib.SMTP(host, port, timeout=30) as smtp:
        smtp.ehlo()
        if starttls:
            smtp.starttls(context=context)
            smtp.ehlo()
        smtp.login(user, password)
        smtp.send_message(msg)


def main() -> int:
    parser = argparse.ArgumentParser(description="Notify about new/undefined L3S PhD internships.")
    parser.add_argument("--dry-run", action="store_true", help="Check and print matches, do not send email or update state.")
    parser.add_argument("--init-state", action="store_true", help="Seed state with current PhD IDs and exit.")
    parser.add_argument("--force-notify", action="store_true", help="Send email even if no new/undefined PhDs found (for testing).")
    args = parser.parse_args()

    load_dotenv(BASE_DIR / ".env")
    STATE_DIR.mkdir(parents=True, exist_ok=True)

    try:
        data = fetch_stages()
    except Exception as e:
        log(f"ERROR fetching stages: {e}")
        return 2

    phds = [x for x in data if is_phd(x)]
    state = load_state()
    seen = set(state.get("seen_phd_ids", []))
    initialized = bool(state.get("initialized"))

    current_ids = [p.get("id") for p in phds if p.get("id") is not None]

    if args.init_state:
        state["seen_phd_ids"] = sorted(set(current_ids))
        state["initialized"] = True
        state["last_checked"] = datetime.now(timezone.utc).isoformat()
        save_state(state)
        log(f"Initialized state with {len(state['seen_phd_ids'])} PhD IDs.")
        return 0

    new_items = [p for p in phds if p.get("id") not in seen]
    undefined_items = [p for p in phds if not phd_student_defined(p)]

    # Avoid flooding on first run: seed state, report only undefined if desired? We'll seed and skip new-items flood.
    if not initialized:
        state["seen_phd_ids"] = sorted(set(current_ids))
        state["initialized"] = True
        state["last_checked"] = datetime.now(timezone.utc).isoformat()
        if args.dry_run:
            log(f"First run (dry-run): would initialize with {len(current_ids)} PhD IDs. Undefined now: {len(undefined_items)}")
            for item in undefined_items:
                log("UNDEFINED: " + (item.get("intitule_en") or str(item.get("id"))))
            return 0
        save_state(state)
        log(f"First run: initialized state with {len(current_ids)} PhD IDs; no new-item notifications sent.")
        if undefined_items:
            subject, body = build_email([], undefined_items)
            try:
                send_email(subject, body)
                log(f"Sent notification for {len(undefined_items)} PhD(s) with undefined student.")
            except Exception as e:
                log(f"ERROR sending email: {e}")
                return 3
        else:
            log("No PhDs with undefined student.")
        return 0

    # After initialization, notify for newly added PhDs and for currently undefined-student PhDs.
    # To avoid repeating undefined alerts every day, track notified undefined IDs.
    notified_undefined = set(state.get("notified_undefined_ids", []))
    undefined_to_notify = [p for p in undefined_items if p.get("id") not in notified_undefined]

    notify_new = new_items
    notify_undefined = undefined_to_notify

    if args.dry_run:
        log(f"Dry run: {len(phds)} PhDs total, {len(notify_new)} new, {len(notify_undefined)} undefined-to-notify.")
        for item in notify_new:
            log("NEW: " + (item.get("intitule_en") or str(item.get("id"))))
        for item in notify_undefined:
            log("UNDEFINED: " + (item.get("intitule_en") or str(item.get("id"))))
        return 0

    if notify_new or notify_undefined or args.force_notify:
        subject, body = build_email(notify_new, notify_undefined)
        if args.force_notify and not notify_new and not notify_undefined:
            subject, body = "L3S PhD notifier test", "Test notification: no new/undefined PhDs detected.\n" + f"Checked: {PAGE_URL}\n"
        try:
            send_email(subject, body)
            log(f"Email sent. new={len(notify_new)} undefined={len(notify_undefined)}")
        except Exception as e:
            log(f"ERROR sending email: {e}")
            return 3
    else:
        log(f"No notifications. PhDs={len(phds)} new=0 undefined_new=0")

    # Update state
    state["seen_phd_ids"] = sorted(set(current_ids) | seen)
    # Keep undefined notifications for IDs still undefined; if they become defined later, drop them so re-undefined triggers again.
    still_undefined_ids = {p.get("id") for p in undefined_items if p.get("id") is not None}
    state["notified_undefined_ids"] = sorted((notified_undefined | {p.get("id") for p in notify_undefined}) & still_undefined_ids | ({p.get("id") for p in notify_undefined} & still_undefined_ids))
    state["last_checked"] = datetime.now(timezone.utc).isoformat()
    state["initialized"] = True
    save_state(state)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

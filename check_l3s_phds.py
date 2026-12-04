#!/usr/bin/env python3
import argparse
import json
import os
import smtplib
import ssl
import sys
import urllib.error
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


def is_available(item: dict) -> bool:
    return str(item.get("statut", "")).lower() == "available"


def phd_student_defined(item: dict) -> bool:
    return len(student_names(item)) > 0


def is_cotutelle(item: dict) -> bool:
    cot = (item.get("cotutelle") or "").strip()
    if cot:
        return True
    # Fallback: detect in description/text fields.
    hay = " ".join([
        str(item.get("cotutelle") or ""),
        str(item.get("description_fr") or ""),
        str(item.get("description_en") or ""),
        str(item.get("intitule_fr") or ""),
        str(item.get("intitule_en") or ""),
    ]).lower()
    markers = ["cotutelle", "co-tutelle", "joint supervision", "jointly supervised", "double degree", "thèse en cotutelle"]
    return any(m in hay for m in markers)


def load_state() -> dict:
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {"seen_phd_ids": [], "initialized": False, "notified_undefined_ids": []}


def save_state(state: dict) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")


def item_summary(item: dict) -> dict:
    names = student_names(item)
    supervisors = []
    for e in (item.get("encadrants") or []) + (item.get("co_encadrants") or []):
        u = e.get("user") or {}
        n = f"{u.get('first_name','') or ''} {u.get('last_name','') or ''}".strip()
        if n:
            supervisors.append(n)
    cot_detail = (item.get("cotutelle") or "").strip()
    return {
        "id": item.get("id"),
        "title": item.get("intitule_en") or item.get("intitule_fr") or "(no title)",
        "status": item.get("statut_label") or item.get("statut") or "?",
        "student_defined": "Yes" if names else "No",
        "student": ", ".join(names) if names else "NOT DEFINED",
        "cotutelle": "Yes" if is_cotutelle(item) else "No",
        "cotutelle_detail": cot_detail,
        "supervisors": ", ".join(supervisors) if supervisors else "N/A",
        "url": f"https://l3s.tn/internships/{item.get('id')}",
    }


def format_item(item: dict) -> str:
    s = item_summary(item)
    cot = s["cotutelle"] + (f" ({s['cotutelle_detail']})" if s["cotutelle_detail"] else "")
    return (
        f"- {s['title']}\n"
        f"  Status: {s['status']}\n"
        f"  PhD student defined: {s['student_defined']}\n"
        f"  PhD student: {s['student']}\n"
        f"  Cotutelle: {cot}\n"
        f"  Supervisors: {s['supervisors']}\n"
        f"  URL: {s['url']}\n"
        f"  ID: {s['id']}"
    )


def _esc(v: object) -> str:
    return (
        str(v)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def render_table_html(items: list[dict]) -> str:
    headers = ["Status", "New", "PhD title", "Student defined", "Student", "Cotutelle", "Supervisors", "Link"]
    th = "".join(f'<th style="padding:10px 8px;border:1px solid #d0d7de;background:#f6f8fa;text-align:left;font-size:13px;">{_esc(h)}</th>' for h in headers)
    rows = []
    for item in items:
        s = item_summary(item)
        cot = s["cotutelle"] + (f" ({s['cotutelle_detail']})" if s["cotutelle_detail"] else "")
        new_flag = "YES" if item.get("_is_new") else "No"
        status_color = "#1a7f37" if str(s["status"]).lower() == "available" else "#57606a"
        student_color = "#b42318" if s["student_defined"] == "No" else "#1a7f37"
        new_style = "color:#b42318;font-weight:700;" if item.get("_is_new") else "color:#57606a;"
        link = f'<a href="{_esc(s["url"])}" style="color:#0969da;text-decoration:none;">Open</a>'
        cells = [
            f'<span style="color:{status_color};font-weight:600;">{_esc(s["status"])}</span>',
            f'<span style="{new_style}">{_esc(new_flag)}</span>',
            f'<div style="font-weight:600;color:#24292f;">{_esc(s["title"])}</div><div style="color:#57606a;font-size:12px;">ID: {_esc(s["id"])}</div>',
            f'<span style="color:{student_color};font-weight:600;">{_esc(s["student_defined"])}</span>',
            _esc(s["student"]),
            _esc(cot),
            _esc(s["supervisors"]),
            link,
        ]
        tds = "".join(f'<td style="padding:9px 8px;border:1px solid #d0d7de;vertical-align:top;font-size:13px;line-height:1.4;">{c}</td>' for c in cells)
        rows.append(f"<tr>{tds}</tr>")
    if not rows:
        rows.append(f'<tr><td colspan="{len(headers)}" style="padding:12px;border:1px solid #d0d7de;color:#57606a;">No available PhDs found.</td></tr>')
    return (
        '<table style="border-collapse:collapse;width:100%;font-family:Segoe UI,Arial,sans-serif;">'
        f"<thead><tr>{th}</tr></thead><tbody>{''.join(rows)}</tbody></table>"
    )


def build_report(phds: list[dict], new_items: list[dict], undefined_items: list[dict]) -> tuple[str, str, str]:
    new_ids = {p.get("id") for p in new_items}
    display_items = []
    for p in phds:
        item = dict(p)
        item["_is_new"] = p.get("id") in new_ids
        display_items.append(item)

    lines = [
        "L3S PhD notifier report",
        f"Checked: {PAGE_URL}",
        f"API: {API_URL}",
        f"Time: {datetime.now().astimezone().isoformat(timespec='seconds')}",
        "",
        f"Available PhDs found: {len(phds)}",
        f"New available PhDs since last check: {len(new_items)}",
        "",
    ]
    if new_items:
        lines.append(f"NEW available PhD(s) ({len(new_items)}):")
        for item in new_items:
            lines.append(format_item(item))
            lines.append("")
    else:
        lines.append("No new available PhDs added since last check.")
        lines.append("")

    lines.append("All currently available PhD(s):")
    if phds:
        for item in phds:
            lines.append(format_item(item))
            lines.append("")
    else:
        lines.append("- None")
        lines.append("")

    if undefined_items:
        lines.append(f"Available PhD(s) with student NOT defined ({len(undefined_items)}):")
        for item in undefined_items:
            lines.append(format_item(item))
            lines.append("")

    body = "\n".join(lines).rstrip() + "\n"

    summary_color = "#b42318" if new_items else "#1a7f37"
    summary_text = f"{len(new_items)} new available PhD(s)" if new_items else "No new available PhDs"
    html = f"""
<div style="font-family:Segoe UI,Arial,sans-serif;color:#24292f;line-height:1.45;">
  <h2 style="margin:0 0 8px 0;">L3S PhD notifier report</h2>
  <p style="margin:0 0 14px 0;color:#57606a;">
    Checked: <a href="{_esc(PAGE_URL)}">{_esc(PAGE_URL)}</a><br/>
    Time: {_esc(datetime.now().astimezone().isoformat(timespec='seconds'))}
  </p>
  <div style="margin:0 0 14px 0;padding:12px 14px;border:1px solid #d0d7de;border-radius:8px;background:#f6f8fa;">
    <div style="font-size:16px;font-weight:700;color:{summary_color};">{_esc(summary_text)}</div>
    <div style="margin-top:6px;color:#57606a;">Available PhDs found: <strong>{len(phds)}</strong> &nbsp;|&nbsp; New since last check: <strong>{len(new_items)}</strong> &nbsp;|&nbsp; Without student: <strong>{len(undefined_items)}</strong></div>
  </div>
  {render_table_html(display_items)}
  <p style="margin:14px 0 0 0;color:#57606a;font-size:12px;">
    Legend: <strong>Student defined</strong> = has a student in the L3S entry. <strong>Cotutelle</strong> = cotutelle/joint supervision detected.
  </p>
</div>
""".strip()

    if new_items:
        subject = f"L3S PhD update: {len(new_items)} new available PhD(s)"
    elif undefined_items:
        subject = f"L3S PhD update: {len(undefined_items)} available PhD(s) without student"
    else:
        subject = "L3S PhD update: no new available PhDs"
    return subject, body, html


def send_email(subject: str, body: str, html: str | None = None) -> None:
    resend_key = os.environ.get("RESEND_API_KEY", "").strip()
    to_raw = (os.environ.get("NOTIFY_TO", "") or os.environ.get("EMAIL_TO", "")).strip()
    from_addr = (os.environ.get("NOTIFY_FROM", "") or os.environ.get("RESEND_FROM", "") or os.environ.get("SMTP_USER", "")).strip()
    prefix = os.environ.get("SUBJECT_PREFIX", "").strip()
    full_subject = f"{prefix} {subject}".strip() if prefix else subject
    if not to_raw:
        raise RuntimeError("Missing recipient. Set NOTIFY_TO (or EMAIL_TO).")
    recipients = [x.strip() for x in to_raw.split(",") if x.strip()]

    if resend_key:
        # Resend API (same setup style as nouvelair-flight-notifier)
        if not from_addr:
            from_addr = "L3S PhD Notifier <onboarding@resend.dev>"
        payload_obj = {
            "from": from_addr,
            "to": recipients,
            "subject": full_subject,
            "text": body,
        }
        if html:
            payload_obj["html"] = html
        payload = json.dumps(payload_obj).encode("utf-8")
        req = urllib.request.Request(
            "https://api.resend.com/emails",
            data=payload,
            headers={"Authorization": f"Bearer {resend_key}", "Content-Type": "application/json", "User-Agent": "l3s-phd-notifier/1.0"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                resp = r.read().decode("utf-8", "ignore")
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "ignore")
            raise RuntimeError(f"Resend HTTP {e.code}: {detail[:500]}") from e
        log(f"Resend response: {resp[:200]}")
        return

    host = os.environ.get("SMTP_HOST", "").strip()
    port = int(os.environ.get("SMTP_PORT", "587"))
    user = os.environ.get("SMTP_USER", "").strip()
    password = os.environ.get("SMTP_PASSWORD", "")
    starttls = os.environ.get("SMTP_STARTTLS", "true").lower() in {"1", "true", "yes"}

    if not host or not user or not password:
        raise RuntimeError("Missing email config. Set RESEND_API_KEY or SMTP_HOST/SMTP_USER/SMTP_PASSWORD.")

    msg = EmailMessage()
    msg["Subject"] = full_subject
    msg["From"] = from_addr or user
    msg["To"] = ", ".join(recipients)
    msg.set_content(body)
    if html:
        msg.add_alternative(html, subtype="html")

    context = ssl.create_default_context()
    with smtplib.SMTP(host, port, timeout=30) as smtp:
        smtp.ehlo()
        if starttls:
            smtp.starttls(context=context)
            smtp.ehlo()
        smtp.login(user, password)
        smtp.send_message(msg)


def main() -> int:
    parser = argparse.ArgumentParser(description="Notify about new available L3S PhD internships.")
    parser.add_argument("--dry-run", action="store_true", help="Check and print report, do not send email or update state.")
    parser.add_argument("--init-state", action="store_true", help="Seed state with current available PhD IDs and exit.")
    parser.add_argument("--force-notify", action="store_true", help="Send email even if no new/undefined PhDs found (for testing).")
    parser.add_argument("--include-non-available", action="store_true", help="Also consider non-available PhDs (debug).")
    parser.add_argument("--preview-example", action="store_true", help="Send a sample 'new available PhD' email using a real PhD entry as example.")
    args = parser.parse_args()

    load_dotenv(BASE_DIR / ".env")
    STATE_DIR.mkdir(parents=True, exist_ok=True)

    try:
        data = fetch_stages()
    except Exception as e:
        log(f"ERROR fetching stages: {e}")
        return 2

    if args.preview_example:
        phds_all = [x for x in data if is_phd(x)]
        if not phds_all:
            log("No PhD entries found to use as example.")
            return 2
        example = dict(phds_all[0])
        example["statut"] = "available"
        example["statut_label"] = "Available"
        subject, body, html = build_report([example], [example], [] if phd_student_defined(example) else [example])
        if args.dry_run:
            print("SUBJECT:", subject)
            print(body)
            return 0
        try:
            send_email(subject, body, html)
            log("Sent preview example email.")
        except Exception as e:
            log(f"ERROR sending email: {e}")
            return 3
        return 0

    phds_all = [x for x in data if is_phd(x)]
    phds = phds_all if args.include_non_available else [x for x in phds_all if is_available(x)]

    state = load_state()
    seen = set(state.get("seen_phd_ids", []))
    initialized = bool(state.get("initialized"))
    current_ids = [p.get("id") for p in phds if p.get("id") is not None]

    if args.init_state:
        state["seen_phd_ids"] = sorted(set(current_ids))
        state["initialized"] = True
        state["last_checked"] = datetime.now(timezone.utc).isoformat()
        save_state(state)
        log(f"Initialized state with {len(state['seen_phd_ids'])} available PhD IDs.")
        return 0

    new_items = [p for p in phds if p.get("id") not in seen]
    undefined_items = [p for p in phds if not phd_student_defined(p)]

    if not initialized:
        state["seen_phd_ids"] = sorted(set(current_ids))
        state["initialized"] = True
        state["last_checked"] = datetime.now(timezone.utc).isoformat()
        subject, body, html = build_report(phds, [], undefined_items)
        if args.dry_run:
            log(f"First run (dry-run): would initialize with {len(current_ids)} available PhD IDs.")
            print("SUBJECT:", subject)
            print(body)
            return 0
        try:
            send_email(subject, body, html)
            log("Sent initial status email.")
        except Exception as e:
            log(f"ERROR sending email: {e}")
            return 3
        save_state(state)
        log(f"First run: initialized state with {len(current_ids)} available PhD IDs.")
        return 0

    notified_undefined = set(state.get("notified_undefined_ids", []))
    undefined_to_notify = [p for p in undefined_items if p.get("id") not in notified_undefined]
    notify_new = new_items
    notify_undefined = undefined_to_notify

    subject, body, html = build_report(phds, notify_new, undefined_items)

    if args.dry_run:
        log(f"Dry run: {len(phds)} available PhDs total, {len(notify_new)} new, {len(notify_undefined)} undefined-to-notify.")
        print("SUBJECT:", subject)
        print(body)
        return 0

    should_send = bool(notify_new or notify_undefined or args.force_notify)
    if should_send:
        try:
            send_email(subject, body, html)
            log(f"Email sent. new={len(notify_new)} undefined_new={len(notify_undefined)}")
        except Exception as e:
            log(f"ERROR sending email: {e}")
            return 3
    else:
        log(f"No notifications. available_phds={len(phds)} new=0 undefined_new=0")

    state["seen_phd_ids"] = sorted(set(current_ids) | seen)
    still_undefined_ids = {p.get("id") for p in undefined_items if p.get("id") is not None}
    state["notified_undefined_ids"] = sorted(
        ((notified_undefined | {p.get("id") for p in notify_undefined}) & still_undefined_ids)
        | ({p.get("id") for p in notify_undefined} & still_undefined_ids)
    )
    state["last_checked"] = datetime.now(timezone.utc).isoformat()
    state["initialized"] = True
    save_state(state)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

import os, smtplib, mimetypes
from email.message import EmailMessage
from email.utils import formataddr

class NotConfigured(Exception): pass

def send(to, subject, body, attachment=None, attach_name=None, from_name="", reply_to=None):
    host, user, pw = os.getenv("SMTP_HOST"), os.getenv("SMTP_USER"), os.getenv("SMTP_PASSWORD")
    if not (host and user and pw):
        raise NotConfigured("Email is not set up. Add SMTP_HOST, SMTP_PORT, SMTP_USER and SMTP_PASSWORD to .env (Gmail needs an app password).")
    port = int(os.getenv("SMTP_PORT", "587"))
    msg = EmailMessage()
    msg["From"] = formataddr((from_name, os.getenv("SMTP_FROM", user)))
    msg["To"], msg["Subject"] = to, subject
    if reply_to: msg["Reply-To"] = reply_to
    msg.set_content(body)
    if attachment and os.path.exists(attachment):
        ctype, _ = mimetypes.guess_type(attachment)
        main, sub = (ctype or "application/octet-stream").split("/", 1)
        with open(attachment, "rb") as f:
            msg.add_attachment(f.read(), maintype=main, subtype=sub, filename=attach_name or os.path.basename(attachment))
    s = smtplib.SMTP_SSL(host, port, timeout=30) if port == 465 else smtplib.SMTP(host, port, timeout=30)
    with s:
        if port != 465: s.starttls()
        s.login(user, pw)
        s.send_message(msg)

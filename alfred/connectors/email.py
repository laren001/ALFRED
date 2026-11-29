"""Email connector for Gmail IMAP/SMTP operations."""

from __future__ import annotations

import email
import imaplib
import smtplib
import ssl
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any, Dict, List, Optional

from .base import BaseConnector


@dataclass
class EmailConfig:
    """Configuration for email connector."""
    user: str
    app_password: str
    imap_server: str = "imap.gmail.com"
    imap_port: int = 993
    smtp_server: str = "smtp.gmail.com"
    smtp_port: int = 587
    use_ssl: bool = True


@dataclass
class EmailMessage:
    """Represents an email message."""
    uid: str
    subject: str
    sender: str
    recipient: str
    date: datetime
    body_text: str
    body_html: Optional[str] = None
    is_read: bool = False
    is_flagged: bool = False
    labels: List[str] = field(default_factory=list)
    attachments: List[Dict[str, Any]] = field(default_factory=list)


class EmailConnector(BaseConnector):
    """Connector for Gmail IMAP/SMTP operations."""

    def __init__(
        self,
        user: str,
        app_password: str,
        imap_server: str = "imap.gmail.com",
        imap_port: int = 993,
        smtp_server: str = "smtp.gmail.com",
        smtp_port: int = 587,
        **kwargs,
    ):
        super().__init__(api_key="", **kwargs)
        self.config = EmailConfig(
            user=user,
            app_password=app_password,
            imap_server=imap_server,
            imap_port=imap_port,
            smtp_server=smtp_server,
            smtp_port=smtp_port,
        )
        self._imap: Optional[imaplib.IMAP4_SSL] = None
        self._smtp: Optional[smtplib.SMTP] = None

    # --- Connection Management ---

    def _connect_imap(self) -> imaplib.IMAP4_SSL:
        """Establish IMAP connection."""
        if self._imap is None:
            self._imap = imaplib.IMAP4_SSL(self.config.imap_server, self.config.imap_port)
            self._imap.login(self.config.user, self.config.app_password)
        return self._imap

    def _connect_smtp(self) -> smtplib.SMTP:
        """Establish SMTP connection."""
        if self._smtp is None:
            self._smtp = smtplib.SMTP(self.config.smtp_server, self.config.smtp_port)
            self._smtp.starttls(context=ssl.create_default_context())
            self._smtp.login(self.config.user, self.config.app_password)
        return self._smtp

    def close(self):
        """Close connections."""
        if self._imap:
            try:
                self._imap.close()
                self._imap.logout()
            except Exception:
                pass
            self._imap = None
        if self._smtp:
            try:
                self._smtp.quit()
            except Exception:
                pass
            self._smtp = None

    # --- Email Reading ---

    async def read_emails(
        self,
        folder: str = "INBOX",
        limit: int = 20,
        unread_only: bool = False,
        since_days: int = 7,
        search_query: str = None,
    ) -> Dict[str, Any]:
        """
        Read emails from Gmail.

        Args:
            folder: IMAP folder (INBOX, SENT, DRAFTS, etc.)
            limit: Maximum number of emails to fetch
            unread_only: Only fetch unread emails
            since_days: Only fetch emails from last N days
            search_query: Custom IMAP search query

        Returns:
            Dict with emails list and metadata
        """
        imap = self._connect_imap()
        imap.select(folder)

        # Build search criteria
        criteria = []
        if unread_only:
            criteria.append("UNSEEN")
        if since_days > 0:
            since_date = (datetime.now() - timedelta(days=since_days)).strftime("%d-%b-%Y")
            criteria.append(f'SINCE "{since_date}"')
        if search_query:
            criteria.append(search_query)

        search_criteria = " ".join(criteria) if criteria else "ALL"
        status, messages = imap.search(None, search_criteria)

        if status != "OK":
            return {"text": "Failed to search emails", "emails": [], "metadata": {"error": "search_failed"}}

        email_uids = messages[0].split()
        # Get most recent first
        email_uids = email_uids[-limit:] if limit > 0 else email_uids
        email_uids.reverse()

        emails = []
        for uid in email_uids:
            try:
                email_msg = await self._fetch_email(imap, uid)
                if email_msg:
                    emails.append(email_msg)
            except Exception as e:
                print(f"Error fetching email {uid}: {e}")

        # Format output
        text_parts = [f"Found {len(emails)} emails in {folder}:"]
        for i, msg in enumerate(emails, 1):
            status = "📧" if not msg.is_read else "✓"
            text_parts.append(
                f"{i}. {status} {msg.sender} — {msg.subject} ({msg.date.strftime('%Y-%m-%d %H:%M')})"
            )

        return {
            "text": "\n".join(text_parts),
            "emails": [self._email_to_dict(e) for e in emails],
            "metadata": {"folder": folder, "count": len(emails)},
        }

    async def _fetch_email(self, imap: imaplib.IMAP4_SSL, uid: bytes) -> Optional[EmailMessage]:
        """Fetch and parse a single email."""
        status, msg_data = imap.fetch(uid, "(RFC822 FLAGS)")
        if status != "OK":
            return None

        raw_email = msg_data[0][1]
        msg = email.message_from_bytes(raw_email)

        # Parse flags
        flags = msg_data[0][0].decode() if isinstance(msg_data[0][0], bytes) else str(msg_data[0][0])
        is_read = "\\Seen" in flags
        is_flagged = "\\Flagged" in flags

        # Extract body
        body_text = ""
        body_html = None
        attachments = []

        if msg.is_multipart():
            for part in msg.walk():
                content_type = part.get_content_type()
                content_disposition = str(part.get("Content-Disposition", ""))

                if "attachment" in content_disposition:
                    filename = part.get_filename()
                    if filename:
                        attachments.append({
                            "filename": filename,
                            "content_type": content_type,
                            "size": len(part.get_payload(decode=True) or b""),
                        })
                elif content_type == "text/plain" and not body_text:
                    body_text = part.get_payload(decode=True).decode(errors="ignore")
                elif content_type == "text/html" and not body_html:
                    body_html = part.get_payload(decode=True).decode(errors="ignore")
        else:
            content_type = msg.get_content_type()
            payload = msg.get_payload(decode=True)
            if payload:
                if content_type == "text/html":
                    body_html = payload.decode(errors="ignore")
                else:
                    body_text = payload.decode(errors="ignore")

        # Parse date
        date_str = msg.get("Date", "")
        try:
            from email.utils import parsedate_to_datetime
            date = parsedate_to_datetime(date_str)
        except Exception:
            date = datetime.now()

        return EmailMessage(
            uid=uid.decode() if isinstance(uid, bytes) else str(uid),
            subject=msg.get("Subject", "(No Subject)"),
            sender=msg.get("From", ""),
            recipient=msg.get("To", ""),
            date=date,
            body_text=body_text[:5000],  # Truncate for token limits
            body_html=body_html[:5000] if body_html else None,
            is_read=is_read,
            is_flagged=is_flagged,
            labels=self._extract_labels(flags),
            attachments=attachments,
        )

    def _extract_labels(self, flags: str) -> List[str]:
        """Extract Gmail labels from IMAP flags."""
        labels = []
        # Gmail labels appear as X-GM-LABELS in fetch response
        # This is a simplified version
        return labels

    def _email_to_dict(self, msg: EmailMessage) -> Dict[str, Any]:
        """Convert EmailMessage to dict."""
        return {
            "uid": msg.uid,
            "subject": msg.subject,
            "sender": msg.sender,
            "recipient": msg.recipient,
            "date": msg.date.isoformat(),
            "body_text": msg.body_text,
            "body_html": msg.body_html,
            "is_read": msg.is_read,
            "is_flagged": msg.is_flagged,
            "labels": msg.labels,
            "attachments": msg.attachments,
        }

    # --- Email Writing/Sending ---

    async def write_email(
        self,
        to: str,
        subject: str,
        body: str,
        cc: str = None,
        bcc: str = None,
        html_body: str = None,
        attachments: List[Dict[str, Any]] = None,
        save_as_draft: bool = False,
    ) -> Dict[str, Any]:
        """
        Compose and send (or save as draft) an email.

        Args:
            to: Recipient email address
            subject: Email subject
            body: Plain text body
            cc: CC recipients
            bcc: BCC recipients
            html_body: HTML version of body
            attachments: List of {filename, content, content_type}
            save_as_draft: If True, save to Drafts instead of sending

        Returns:
            Dict with result
        """
        msg = MIMEMultipart("alternative")
        msg["From"] = self.config.user
        msg["To"] = to
        msg["Subject"] = subject
        if cc:
            msg["Cc"] = cc
        if bcc:
            msg["Bcc"] = bcc

        # Attach plain text
        msg.attach(MIMEText(body, "plain"))

        # Attach HTML if provided
        if html_body:
            msg.attach(MIMEText(html_body, "html"))

        # Handle attachments
        if attachments:
            for att in attachments:
                from email.mime.base import MIMEBase
                from email import encoders
                part = MIMEBase("application", "octet-stream")
                part.set_payload(att["content"])
                encoders.encode_base64(part)
                part.add_header(
                    "Content-Disposition",
                    f'attachment; filename="{att["filename"]}"',
                )
                msg.attach(part)

        if save_as_draft:
            return await self._save_draft(msg)
        else:
            return await self._send_email(msg, to, cc, bcc)

    async def _send_email(
        self,
        msg: MIMEMultipart,
        to: str,
        cc: str = None,
        bcc: str = None,
    ) -> Dict[str, Any]:
        """Send email via SMTP."""
        smtp = self._connect_smtp()

        recipients = [to]
        if cc:
            recipients.extend([e.strip() for e in cc.split(",")])
        if bcc:
            recipients.extend([e.strip() for e in bcc.split(",")])

        smtp.sendmail(self.config.user, recipients, msg.as_string())

        return {
            "text": f"Email sent to {to}",
            "metadata": {"sent_to": recipients, "subject": msg["Subject"]},
        }

    async def _save_draft(self, msg: MIMEMultipart) -> Dict[str, Any]:
        """Save email as draft via IMAP."""
        imap = self._connect_imap()
        imap.append("DRAFTS", "", imaplib.Time2Internaldate(datetime.now()), msg.as_bytes())

        return {
            "text": "Email saved as draft",
            "metadata": {"subject": msg["Subject"]},
        }

    # --- Email Triage ---

    async def triage_emails(
        self,
        uids: List[str],
        action: str,
        folder: str = "INBOX",
    ) -> Dict[str, Any]:
        """
        Perform triage actions on emails.

        Args:
            uids: List of email UIDs
            action: One of "read", "unread", "flag", "unflag", "archive", "delete", "spam"
            folder: Source folder

        Returns:
            Dict with result
        """
        imap = self._connect_imap()
        imap.select(folder)

        flag_map = {
            "read": "+FLAGS",
            "unread": "-FLAGS",
            "flag": "+FLAGS",
            "unflag": "-FLAGS",
        }

        flag_value_map = {
            "read": "\\Seen",
            "unread": "\\Seen",
            "flag": "\\Flagged",
            "unflag": "\\Flagged",
        }

        success_count = 0
        for uid in uids:
            try:
                if action in flag_map:
                    imap.store(uid, flag_map[action], flag_value_map[action])
                elif action == "archive":
                    # Gmail: remove INBOX label
                    imap.store(uid, "+X-GM-LABELS", "\\Archive")
                    imap.store(uid, "-X-GM-LABELS", "INBOX")
                elif action == "delete":
                    imap.store(uid, "+FLAGS", "\\Deleted")
                elif action == "spam":
                    imap.store(uid, "+X-GM-LABELS", "\\Spam")
                success_count += 1
            except Exception as e:
                print(f"Error triaging {uid}: {e}")

        # Expunge if deleted
        if action == "delete":
            imap.expunge()

        action_past = {
            "read": "marked as read",
            "unread": "marked as unread",
            "flag": "flagged",
            "unflag": "unflagged",
            "archive": "archived",
            "delete": "deleted",
            "spam": "marked as spam",
        }.get(action, action)

        return {
            "text": f"{success_count} email(s) {action_past}",
            "metadata": {"action": action, "success_count": success_count, "total": len(uids)},
        }

    # --- Email Processing ---

    async def process_emails(
        self,
        uids: List[str],
        task: str,
        folder: str = "INBOX",
    ) -> Dict[str, Any]:
        """
        Process emails with LLM (summarize, extract, analyze).

        Args:
            uids: List of email UIDs
            task: Processing task (summarize, extract_action_items, extract_contacts, categorize)
            folder: Source folder

        Returns:
            Dict with processed results
        """
        imap = self._connect_imap()
        imap.select(folder)

        emails = []
        for uid in uids:
            email_msg = await self._fetch_email(imap, uid)
            if email_msg:
                emails.append(email_msg)

        if not emails:
            return {"text": "No emails found to process", "metadata": {}}

        # Build prompt for LLM
        email_texts = []
        for e in emails:
            email_texts.append(f"From: {e.sender}\nSubject: {e.subject}\nDate: {e.date}\nBody: {e.body_text}\n---")

        combined = "\n".join(email_texts)

        prompts = {
            "summarize": f"Summarize these emails in 3-5 bullet points:\n{combined}",
            "extract_action_items": f"Extract action items from these emails. Format as a checklist:\n{combined}",
            "extract_contacts": f"Extract all contact information (names, emails, phones) from these emails:\n{combined}",
            "categorize": f"Categorize these emails into: Urgent, Action Required, FYI, Newsletter, Spam:\n{combined}",
        }

        prompt = prompts.get(task, f"Process these emails for: {task}\n{combined}")

        return {
            "text": prompt,  # This will be sent to LLM via router
            "emails": [self._email_to_dict(e) for e in emails],
            "metadata": {"task": task, "email_count": len(emails), "needs_llm": True},
        }

    # --- Health Check ---

    def health_check(self) -> bool:
        """Check if email connections work."""
        try:
            imap = self._connect_imap()
            imap.noop()
            return True
        except Exception:
            return False

    # --- Required BaseConnector Methods ---

    async def generate(self, prompt: str, model: str = None, **kwargs) -> Dict[str, Any]:
        """Not used for email - kept for interface compatibility."""
        return {"text": "Email connector doesn't support generate()", "usage": None}

    async def stream(self, prompt: str, model: str = None, **kwargs):
        """Not used for email - kept for interface compatibility."""
        yield {"text": "Email connector doesn't support stream()", "is_final": True}
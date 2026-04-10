import logging
import aiosmtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from app.config import settings

logger = logging.getLogger(__name__)


class EmailService:
    async def send_release_notification(self, email: str, repo: str, tag: str, release_url: str):
        """Send an email notification about a new GitHub release."""
        subject = f"New release: {repo} — {tag}"
        html_body = f"""
        <html>
          <body>
            <h2>🚀 New Release: <a href="{release_url}">{repo} {tag}</a></h2>
            <p>A new release has been published for the repository you are subscribed to:</p>
            <ul>
              <li><strong>Repository:</strong> {repo}</li>
              <li><strong>Tag:</strong> {tag}</li>
              <li><strong>Release page:</strong> <a href="{release_url}">{release_url}</a></li>
            </ul>
            <hr>
            <small>You are receiving this email because you subscribed to release notifications for {repo}.</small>
          </body>
        </html>
        """
        text_body = f"New release {tag} for {repo}. See: {release_url}"

        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = settings.SMTP_FROM
        msg["To"] = email
        msg.attach(MIMEText(text_body, "plain"))
        msg.attach(MIMEText(html_body, "html"))

        try:
            await aiosmtplib.send(
                msg,
                hostname=settings.SMTP_HOST,
                port=settings.SMTP_PORT,
                username=settings.SMTP_USER,
                password=settings.SMTP_PASSWORD,
                start_tls=True,
            )
            logger.info(f"Email sent to {email} for {repo}@{tag}")
        except Exception as e:
            logger.error(f"Failed to send email to {email}: {e}")
            raise

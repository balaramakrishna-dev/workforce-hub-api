import httpx
from typing import Optional

from app.models.enums import UserRole
from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class EmailService:
    """
    Email service for sending notifications using Microsoft Graph API.
    Uses Azure AD application credentials to send emails.
    """

    @staticmethod
    async def _get_access_token() -> Optional[str]:
        """Get access token from Microsoft using client credentials flow."""
        token_url = f"https://login.microsoftonline.com/{settings.MICROSOFT_TENANT_ID}/oauth2/v2.0/token"

        data = {
            "client_id": settings.MICROSOFT_CLIENT_ID,
            "client_secret": settings.MICROSOFT_CLIENT_SECRET,
            "scope": "https://graph.microsoft.com/.default",
            "grant_type": "client_credentials"
        }

        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(token_url, data=data)
                response.raise_for_status()
                token_data = response.json()
                return token_data.get("access_token")
        except httpx.HTTPStatusError as e:
            logger.error(f"Failed to get access token: {e.response.status_code} - {e.response.text}")
            return None
        except Exception as e:
            logger.error(f"Failed to get access token: {str(e)}")
            return None

    @staticmethod
    async def _send_email(to_email: str, subject: str, body: str) -> bool:
        """Send email using Microsoft Graph API."""
        access_token = await EmailService._get_access_token()

        if not access_token:
            logger.error("Failed to obtain access token for sending email")
            return False

        # Microsoft Graph API endpoint for sending email
        send_mail_url = f"https://graph.microsoft.com/v1.0/users/{settings.SENDER_EMAIL}/sendMail"

        email_payload = {
            "message": {
                "subject": subject,
                "body": {
                    "contentType": "HTML",
                    "content": body
                },
                "toRecipients": [
                    {
                        "emailAddress": {
                            "address": to_email
                        }
                    }
                ]
            },
            "saveToSentItems": "true"
        }

        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json"
        }

        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    send_mail_url,
                    json=email_payload,
                    headers=headers
                )
                response.raise_for_status()
                logger.info(f"Email sent successfully to {to_email}")
                return True
        except httpx.HTTPStatusError as e:
            logger.error(f"Failed to send email to {to_email}: {e.response.status_code} - {e.response.text}")
            return False
        except Exception as e:
            logger.error(f"Failed to send email to {to_email}: {str(e)}")
            return False

    @staticmethod
    async def send_invitation_email(
            email: str,
            invited_role: UserRole,
            inviter_name: str,
            token: str,
            practice_name: Optional[str] = None
    ) -> bool:
        """Send invitation email to new user."""

        invite_url = f"{settings.FRONTEND_URL}/invite?token={token}"
        role_display = invited_role.value.replace('_', ' ').title()

        subject = f"You're invited to join {settings.APP_DISPLAY_NAME} as {role_display}"

        if practice_name:
            body = f"""
            <html>
            <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
                <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
                    <h2 style="color: #2563eb;">You're Invited to {settings.APP_DISPLAY_NAME}</h2>
                    <p>Hello,</p>
                    <p><strong>{inviter_name}</strong> has invited you to join {settings.APP_DISPLAY_NAME}.</p>
                    <table style="margin: 20px 0;">
                        <tr>
                            <td style="padding: 5px 10px; font-weight: bold;">Role:</td>
                            <td style="padding: 5px 10px;">Practice Head</td>
                        </tr>
                        <tr>
                            <td style="padding: 5px 10px; font-weight: bold;">Practice:</td>
                            <td style="padding: 5px 10px;">{practice_name}</td>
                        </tr>
                    </table>
                    <p>Click the button below to accept the invitation:</p>
                    <p style="margin: 30px 0;">
                        <a href="{invite_url}" style="background-color: #2563eb; color: white; padding: 12px 24px; text-decoration: none; border-radius: 5px; display: inline-block;">Accept Invitation</a>
                    </p>
                    <p style="color: #666; font-size: 14px;">This invitation will expire in 7 days.</p>
                    <hr style="border: none; border-top: 1px solid #eee; margin: 30px 0;">
                    <p style="color: #666; font-size: 12px;">Regards,<br>{settings.COMPANY_NAME} Team</p>
                </div>
            </body>
            </html>
            """
        else:
            body = f"""
            <html>
            <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
                <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
                    <h2 style="color: #2563eb;">You're Invited to {settings.APP_DISPLAY_NAME}</h2>
                    <p>Hello,</p>
                    <p><strong>{inviter_name}</strong> has invited you to join {settings.APP_DISPLAY_NAME}.</p>
                    <table style="margin: 20px 0;">
                        <tr>
                            <td style="padding: 5px 10px; font-weight: bold;">Role:</td>
                            <td style="padding: 5px 10px;">{role_display}</td>
                        </tr>
                    </table>
                    <p>Click the button below to accept the invitation:</p>
                    <p style="margin: 30px 0;">
                        <a href="{invite_url}" style="background-color: #2563eb; color: white; padding: 12px 24px; text-decoration: none; border-radius: 5px; display: inline-block;">Accept Invitation</a>
                    </p>
                    <p style="color: #666; font-size: 14px;">This invitation will expire in 7 days.</p>
                    <hr style="border: none; border-top: 1px solid #eee; margin: 30px 0;">
                    <p style="color: #666; font-size: 12px;">Regards,<br>{settings.COMPANY_NAME} Team</p>
                </div>
            </body>
            </html>
            """

        return await EmailService._send_email(email, subject, body)

    @staticmethod
    async def send_role_upgrade_email(
        email: str,
        display_name: str,
        new_role: UserRole,
        upgraded_by: str,
        practice_name: Optional[str] = None
    ) -> bool:
        """Send email notification when user role is upgraded."""

        login_url = f"{settings.FRONTEND_URL}/login"
        role_display = new_role.value.replace('_', ' ').title()

        subject = f"Your role has been upgraded to {role_display}"

        practice_row = ""
        if practice_name:
            practice_row = f"""
            <tr>
                <td style="padding: 5px 10px; font-weight: bold;">Practice:</td>
                <td style="padding: 5px 10px;">{practice_name}</td>
            </tr>
            """

        body = f"""
        <html>
        <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
            <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
                <h2 style="color: #2563eb;">Role Upgrade Notification</h2>
                <p>Hello {display_name},</p>
                <p>Your role in {settings.APP_DISPLAY_NAME} has been upgraded by <strong>{upgraded_by}</strong>.</p>
                <table style="margin: 20px 0;">
                    <tr>
                        <td style="padding: 5px 10px; font-weight: bold;">New Role:</td>
                        <td style="padding: 5px 10px;">{role_display}</td>
                    </tr>
                    {practice_row}
                </table>
                <p>Please login to access your new permissions:</p>
                <p style="margin: 30px 0;">
                    <a href="{login_url}" style="background-color: #2563eb; color: white; padding: 12px 24px; text-decoration: none; border-radius: 5px; display: inline-block;">Login</a>
                </p>
                <hr style="border: none; border-top: 1px solid #eee; margin: 30px 0;">
                <p style="color: #666; font-size: 12px;">Regards,<br>{settings.COMPANY_NAME} Team</p>
            </div>
        </body>
        </html>
        """

        return await EmailService._send_email(email, subject, body)

    @staticmethod
    async def send_practice_head_assignment_email(
        email: str,
        display_name: str,
        practice_name: str,
        assigned_by: str
    ) -> bool:
        """Send email when user is assigned as practice head."""

        login_url = f"{settings.FRONTEND_URL}/login"

        subject = f"You've been assigned as Practice Head for {practice_name}"

        body = f"""
        <html>
        <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
            <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
                <h2 style="color: #2563eb;">Practice Head Assignment</h2>
                <p>Hello {display_name},</p>
                <p><strong>{assigned_by}</strong> has assigned you as Practice Head for <strong>{practice_name}</strong>.</p>
                <p>You now have access to manage this practice, including:</p>
                <ul style="margin: 15px 0;">
                    <li>View and manage practice details</li>
                    <li>Manage team members</li>
                    <li>Oversee practice projects</li>
                </ul>
                <p>Please login to start managing your practice:</p>
                <p style="margin: 30px 0;">
                    <a href="{login_url}" style="background-color: #2563eb; color: white; padding: 12px 24px; text-decoration: none; border-radius: 5px; display: inline-block;">Login</a>
                </p>
                <hr style="border: none; border-top: 1px solid #eee; margin: 30px 0;">
                <p style="color: #666; font-size: 12px;">Regards,<br>{settings.COMPANY_NAME} Team</p>
            </div>
        </body>
        </html>
        """

        return await EmailService._send_email(email, subject, body)

    @staticmethod
    async def send_welcome_email(
        email: str,
        display_name: str,
        role: UserRole
    ) -> bool:
        """Send welcome email to new user on first login."""

        login_url = f"{settings.FRONTEND_URL}/login"
        role_display = role.value.replace('_', ' ').title()

        subject = f"Welcome to {settings.APP_DISPLAY_NAME}!"

        body = f"""
        <html>
        <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
            <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
                <h2 style="color: #2563eb;">Welcome to {settings.APP_DISPLAY_NAME}!</h2>
                <p>Hello {display_name},</p>
                <p>Welcome to {settings.APP_DISPLAY_NAME}. Your account has been successfully created.</p>
                <table style="margin: 20px 0;">
                    <tr>
                        <td style="padding: 5px 10px; font-weight: bold;">Your Role:</td>
                        <td style="padding: 5px 10px;">{role_display}</td>
                    </tr>
                </table>
                <p>You can now login to access the system:</p>
                <p style="margin: 30px 0;">
                    <a href="{login_url}" style="background-color: #2563eb; color: white; padding: 12px 24px; text-decoration: none; border-radius: 5px; display: inline-block;">Login</a>
                </p>
                <p>If you have any questions, please contact your administrator.</p>
                <hr style="border: none; border-top: 1px solid #eee; margin: 30px 0;">
                <p style="color: #666; font-size: 12px;">Regards,<br>{settings.COMPANY_NAME} Team</p>
            </div>
        </body>
        </html>
        """

        return await EmailService._send_email(email, subject, body)

    @staticmethod
    async def send_account_deactivation_email(
        email: str,
        display_name: str
    ) -> bool:
        """Send email when user account is deactivated."""

        subject = f"Your {settings.APP_DISPLAY_NAME} Account Has Been Deactivated"

        body = f"""
        <html>
        <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
            <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
                <h2 style="color: #dc2626;">Account Deactivated</h2>
                <p>Hello {display_name},</p>
                <p>Your {settings.APP_DISPLAY_NAME} account has been deactivated by an administrator.</p>
                <p>You will no longer be able to access the system. If you believe this was done in error, please contact your administrator.</p>
                <hr style="border: none; border-top: 1px solid #eee; margin: 30px 0;">
                <p style="color: #666; font-size: 12px;">Regards,<br>{settings.COMPANY_NAME} Team</p>
            </div>
        </body>
        </html>
        """

        return await EmailService._send_email(email, subject, body)

    @staticmethod
    async def send_account_reactivation_email(
        email: str,
        display_name: str
    ) -> bool:
        """Send email when user account is reactivated."""

        login_url = f"{settings.FRONTEND_URL}/login"

        subject = f"Your {settings.APP_DISPLAY_NAME} Account Has Been Reactivated"

        body = f"""
        <html>
        <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
            <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
                <h2 style="color: #16a34a;">Account Reactivated</h2>
                <p>Hello {display_name},</p>
                <p>Great news! Your {settings.APP_DISPLAY_NAME} account has been reactivated.</p>
                <p>You can now login to access the system:</p>
                <p style="margin: 30px 0;">
                    <a href="{login_url}" style="background-color: #2563eb; color: white; padding: 12px 24px; text-decoration: none; border-radius: 5px; display: inline-block;">Login</a>
                </p>
                <hr style="border: none; border-top: 1px solid #eee; margin: 30px 0;">
                <p style="color: #666; font-size: 12px;">Regards,<br>{settings.COMPANY_NAME} Team</p>
            </div>
        </body>
        </html>
        """

        return await EmailService._send_email(email, subject, body)

    @staticmethod
    async def test_email_configuration() -> dict:
        """Test email configuration by attempting to get access token."""
        try:
            access_token = await EmailService._get_access_token()
            if access_token:
                return {
                    "status": "success",
                    "message": "Email configuration is valid. Access token obtained successfully.",
                    "sender_email": settings.SENDER_EMAIL
                }
            else:
                return {
                    "status": "error",
                    "message": "Failed to obtain access token. Check your Azure AD credentials."
                }
        except Exception as e:
            return {
                "status": "error",
                "message": f"Configuration error: {str(e)}"
            }

    @staticmethod
    async def send_test_email(to_email: str) -> dict:
        """Send a test email to verify the complete email flow."""
        subject = f"{settings.APP_DISPLAY_NAME} - Test Email"
        body = f"""
        <html>
        <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
            <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
                <h2 style="color: #2563eb;">Test Email</h2>
                <p>This is a test email from {settings.APP_DISPLAY_NAME}.</p>
                <p>If you received this email, your email configuration is working correctly!</p>
                <hr style="border: none; border-top: 1px solid #eee; margin: 30px 0;">
                <p style="color: #666; font-size: 12px;">Regards,<br>{settings.COMPANY_NAME} Team</p>
            </div>
        </body>
        </html>
        """

        result = await EmailService._send_email(to_email, subject, body)

        if result:
            return {
                "status": "success",
                "message": f"Test email sent successfully to {to_email}",
                "sender_email": settings.SENDER_EMAIL
            }
        else:
            return {
                "status": "error",
                "message": f"Failed to send test email to {to_email}. Check logs for details."
            }


email_service = EmailService()

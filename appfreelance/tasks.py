from celery import shared_task
from django.core.mail import send_mail
from django.conf import settings


@shared_task(
    bind=True,
    max_retries=3,
    default_retry_delay=10
)
def send_notification_email(self, subject, message, recipient_email):
    try:
        send_mail(
            subject,
            message,
            settings.DEFAULT_FROM_EMAIL,
            [recipient_email],
            fail_silently=False,
        )

    except Exception as exc:
        raise self.retry(exc=exc)
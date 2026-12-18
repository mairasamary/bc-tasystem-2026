from django.core import mail
from django.test import TestCase, override_settings
from main.utils import send_notification_email
from offers.views import send_html_email


@override_settings(ENV='prod', DEFAULT_FROM_EMAIL='sender@example.invalid')
class DeliveryTests(TestCase):
    def notify(self):
        with self.captureOnCommitCallbacks(execute=True):
            send_notification_email('General', 'test@example.invalid', ['Example'])
            send_html_email('Offer', 'test@example.invalid', ['Example'])

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_sender_and_destination(self):
        self.notify()
        self.assertEqual(len(mail.outbox), 2)
        for message in mail.outbox:
            self.assertEqual(message.from_email, 'sender@example.invalid')
            self.assertEqual(message.to, ['test@example.invalid'])

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.dummy.EmailBackend')
    def test_disabled_delivery(self):
        self.notify()
        self.assertEqual(mail.outbox, [])

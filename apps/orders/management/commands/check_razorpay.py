from django.core.management.base import BaseCommand

from apps.orders import razorpay


class Command(BaseCommand):
    help = "Show whether online payments (Razorpay) are switched on, and optionally test the keys."

    def add_arguments(self, parser):
        parser.add_argument('--online', action='store_true', help='Also contact Razorpay to test the keys.')

    def handle(self, *args, **options):
        if razorpay.is_configured():
            mode = 'TEST mode' if razorpay.is_test_mode() else 'LIVE mode'
            self.stdout.write(self.style.SUCCESS(f"Online payments: ON ({mode})"))
            if options['online']:
                ok, message = razorpay.check_connection()
                self.stdout.write((self.style.SUCCESS if ok else self.style.ERROR)(message))
        else:
            problem = razorpay.key_problem()
            self.stdout.write(self.style.WARNING(f"Online payments: OFF – {problem} Only Cash on Delivery will be offered."))
            from django.conf import settings
            from config.envfile import diagnose
            for note in diagnose(settings.BASE_DIR):
                self.stdout.write(f"   {note}")

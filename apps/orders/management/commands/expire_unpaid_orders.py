from django.core.management.base import BaseCommand

from apps.orders.services import expire_unpaid_orders


class Command(BaseCommand):
    help = "Cancel online orders not paid within 30 minutes and return their stock (run every few minutes on the server)."

    def handle(self, *args, **options):
        count = expire_unpaid_orders()
        self.stdout.write(f"Cancelled {count} unpaid order(s).")

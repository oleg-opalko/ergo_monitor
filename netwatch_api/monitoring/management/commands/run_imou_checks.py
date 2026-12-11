import asyncio

from django.core.management.base import BaseCommand

from monitoring.imou_worker import run_imou_checks


class Command(BaseCommand):
    help = "Run due Imou checks once for all configured organizations."

    def handle(self, *args, **options):
        recorded = asyncio.run(run_imou_checks())
        self.stdout.write(f"Recorded {recorded} Imou check result(s).")

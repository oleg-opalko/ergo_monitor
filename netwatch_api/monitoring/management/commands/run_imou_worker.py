import asyncio
import logging

from django.core.management.base import BaseCommand, CommandError

from monitoring.imou_worker import run_imou_checks


logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Continuously run due Imou checks for all configured organizations."

    def add_arguments(self, parser):
        parser.add_argument("--poll-interval", type=int, default=30)

    def handle(self, *args, **options):
        poll_interval = options["poll_interval"]
        if poll_interval < 1:
            raise CommandError("--poll-interval must be at least 1 second.")

        try:
            asyncio.run(self.run_worker(poll_interval))
        except KeyboardInterrupt:
            self.stdout.write("Imou worker stopped.")

    async def run_worker(self, poll_interval: int) -> None:
        while True:
            try:
                recorded = await run_imou_checks()
                if recorded:
                    self.stdout.write(f"Recorded {recorded} Imou check result(s).")
            except Exception:
                logger.exception("Imou worker pass failed.")
            await asyncio.sleep(poll_interval)

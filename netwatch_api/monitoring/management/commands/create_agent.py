import hashlib
import os
import secrets
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from monitoring.models import Agent, Site


class Command(BaseCommand):
    help = "Create a site agent and save its bearer token to a private file."

    def add_arguments(self, parser):
        parser.add_argument("site_id")
        parser.add_argument("--name", required=True)
        parser.add_argument("--token-file", required=True)

    def handle(self, *args, **options):
        try:
            site = Site.objects.get(pk=options["site_id"])
        except (Site.DoesNotExist, ValidationError, ValueError) as exc:
            raise CommandError("Site not found.") from exc

        token_path = Path(options["token_file"]).expanduser().resolve()
        if token_path.is_relative_to(settings.BASE_DIR.parent):
            raise CommandError("Choose a token file path outside the repository.")
        if not options["name"].strip() or len(options["name"].strip()) > 160:
            raise CommandError("Agent name must contain 1 to 160 characters.")

        token = secrets.token_urlsafe(32)
        agent = Agent.objects.create(
            site=site,
            name=options["name"].strip(),
            token_hash=hashlib.sha256(token.encode("ascii")).hexdigest(),
        )
        created_file = False
        try:
            descriptor = os.open(
                token_path,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                0o600,
            )
            created_file = True
            with os.fdopen(descriptor, "w", encoding="ascii") as token_file:
                token_file.write(token)
        except OSError as exc:
            agent.delete()
            if created_file:
                token_path.unlink(missing_ok=True)
            raise CommandError("Could not create the private token file.") from exc

        self.stdout.write(f"Agent {agent.id} created; token saved to {token_path}.")

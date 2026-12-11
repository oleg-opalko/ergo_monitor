import getpass

from django.core.exceptions import ImproperlyConfigured, ValidationError
from django.core.management.base import BaseCommand, CommandError

from monitoring.imou_credentials import encrypt_secret
from monitoring.models import ImouIntegration, Organization


class Command(BaseCommand):
    help = "Store encrypted Imou credentials for an organization."

    def add_arguments(self, parser):
        parser.add_argument("organization_id")

    def handle(self, *args, **options):
        try:
            organization = Organization.objects.get(
                pk=options["organization_id"], is_active=True
            )
        except (Organization.DoesNotExist, ValidationError, ValueError) as exc:
            raise CommandError("Organization not found.") from exc

        try:
            encrypt_secret("key validation")
        except ImproperlyConfigured as exc:
            raise CommandError(str(exc)) from exc

        app_id = input("Imou App ID: ").strip()
        app_secret = getpass.getpass("Imou App Secret: ").strip()
        if not app_id or not app_secret:
            raise CommandError("Both Imou credentials are required.")

        try:
            encrypted_app_secret = encrypt_secret(app_secret)
        except ImproperlyConfigured as exc:
            raise CommandError(str(exc)) from exc

        ImouIntegration.objects.update_or_create(
            organization=organization,
            defaults={
                "app_id": app_id,
                "encrypted_app_secret": encrypted_app_secret,
                "encrypted_access_token": "",
                "token_expires_at": None,
                "is_active": True,
            },
        )
        self.stdout.write(f"Imou integration configured for organization {organization.pk}.")

from django.core.management import BaseCommand, call_command


class Command(BaseCommand):
    help = "Delete all database records while preserving the database schema and migration history."

    def handle(self, *args, **options):
        self.stdout.write("Clearing database...")

        call_command("flush", interactive=False)

        self.stdout.write(
            self.style.SUCCESS(
                "Database successfully cleared. All tables and migration history have been preserved."
            )
        )

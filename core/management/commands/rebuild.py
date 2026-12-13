from django.core.management import BaseCommand, call_command


class Command(BaseCommand):
    help = "Run nuke, admin and bake commands in sequence."

    def handle(self, *args, **options):
        commands = ["nuke", "admin", "bake"]

        for command in commands:
            self.stdout.write(f"Running {command}...")

            call_command(command)

            self.stdout.write(
                self.style.SUCCESS(f"{command} completed successfully.")
            )

        self.stdout.write(
            self.style.SUCCESS("All commands completed successfully.")
        )

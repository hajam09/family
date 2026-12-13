from decouple import config
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import IntegrityError

User = get_user_model()


class Command(BaseCommand):
    help = 'Creates a default admin superuser.'

    def handle(self, *args, **kwargs):
        username = 'admin'
        password = 'admin'

        if User.objects.filter(username=username).exists():
            self.stdout.write(self.style.WARNING(
                f'User "{username}" already exists. Skipping creation.'
            ))
            return

        try:
            user = User.objects.create_superuser(
                username=username,
                email='django.admin@example.com',
                password=password,
                first_name='Django',
                last_name='Admin',
            )

            self.stdout.write(self.style.SUCCESS(
                f'Superuser "{user.username}" created successfully.'
            ))

        except IntegrityError:
            self.stdout.write(self.style.WARNING(
                'Admin user already exists. Skipping creation.'
            ))

        except Exception as e:
            self.stdout.write(self.style.ERROR(
                f'Failed to create admin user: {e}'
            ))
            raise

import random
from datetime import date

from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand
from django.db import transaction
from faker import Faker

from core.models import FamilyTree, ParentChild, Partnership, Person


class Command(BaseCommand):
    help = "Create a realistic, deterministic sample of users and family trees."
    DEFAULT_NUMBER_OF_USERS = 3
    FAMILY_TREES_PER_USER_RANGE = range(1, 3)
    FAMILY_TREES_PER_USER_WEIGHTS = (80, 20)
    DEFAULT_PASSWORD = "admin"
    DEFAULT_SEED = 256
    GENERATION_RANGE = range(3, 10)
    CHILDREN_RANGE = range(0, 5)
    CHILDREN_WEIGHTS = (15, 25, 30, 20, 10)

    @transaction.atomic
    def handle(self, *args, **options):
        seed = self.DEFAULT_SEED
        identity_fake = Faker("en_US")
        identity_fake.seed_instance(seed)
        tree_name_fake = Faker("en_US")
        tree_name_fake.seed_instance(seed)
        tree_count_rng = random.Random(seed)

        user_model = get_user_model()
        user_manager = user_model._default_manager
        self._get_or_create_users(
            user_manager,
            user_model,
            identity_fake,
            self.DEFAULT_NUMBER_OF_USERS,
        )
        users = list(user_manager.order_by("pk"))

        tree_count = 0
        people = []
        parent_child_links = []
        partnerships = []
        tree_fake = Faker("en_US")
        tree_counts = [
            tree_count_rng.choices(
                tuple(self.FAMILY_TREES_PER_USER_RANGE),
                weights=self.FAMILY_TREES_PER_USER_WEIGHTS,
                k=1,
            )[0]
            for _ in users
        ]
        for user, number_of_trees in zip(users, tree_counts):
            for _ in range(number_of_trees):
                tree_name = f"{tree_name_fake.last_name()} Family"
                tree, created = FamilyTree.objects.get_or_create(
                    owner=user, name=tree_name
                )
                tree_seed = seed + tree_count
                tree_fake.seed_instance(tree_seed)
                tree_rng = random.Random(tree_seed)
                if created or not tree.people.exists():
                    tree_people, tree_parent_child_links, tree_partnerships = (
                        self._build_tree(tree, tree_fake, tree_rng)
                    )
                    people.extend(tree_people)
                    parent_child_links.extend(tree_parent_child_links)
                    partnerships.extend(tree_partnerships)
                tree_count += 1

        if people:
            Person.objects.bulk_create(people, batch_size=1000)
            ParentChild.objects.bulk_create(parent_child_links, batch_size=1000)
            for partnership in partnerships:
                if partnership.person_a.pk > partnership.person_b.pk:
                    partnership.person_a, partnership.person_b = (
                        partnership.person_b,
                        partnership.person_a,
                    )
            Partnership.objects.bulk_create(partnerships, batch_size=1000)

        self.stdout.write(
            self.style.SUCCESS(
                f"Generated {tree_count} family trees for {len(users)} users."
            )
        )

    def _get_or_create_users(self, user_manager, user_model, fake, number_of_users):
        username_field = user_model.USERNAME_FIELD
        model_fields = {field.name for field in user_model._meta.get_fields()}
        generated_users = []
        usernames = []
        encoded_password = make_password(self.DEFAULT_PASSWORD)

        for _ in range(number_of_users):
            first_name = fake.first_name()
            last_name = fake.last_name()
            username = (
                fake.unique.email()
                if username_field == "email"
                else fake.unique.user_name()
            )
            usernames.append(username)
            user_fields = {username_field: username}
            if "first_name" in model_fields:
                user_fields["first_name"] = first_name
            if "last_name" in model_fields:
                user_fields["last_name"] = last_name
            if "email" in model_fields and username_field != "email":
                user_fields["email"] = f"{username}@example.com"
            user_fields["password"] = encoded_password
            generated_users.append(user_model(**user_fields))

        existing_users = user_manager.in_bulk(
            usernames, field_name=username_field
        )
        new_users = [
            user
            for user in generated_users
            if getattr(user, username_field) not in existing_users
        ]
        if new_users:
            user_manager.bulk_create(new_users, batch_size=1000)

        users_by_username = user_manager.in_bulk(
            usernames, field_name=username_field
        )
        return [users_by_username[username] for username in usernames]

    def _build_tree(self, tree, fake, rng):
        generations = rng.choices(
            tuple(self.GENERATION_RANGE),
            k=1,
        )[0]
        current_year = date.today().year
        oldest_birth_year = current_year - 40 - (generations - 1) * 28
        people = []
        parent_child_links = []
        partnerships = []

        parent_a = self._create_person(
            tree, fake, rng, oldest_birth_year, surname=fake.last_name()
        )
        people.append(parent_a)
        parent_b_gender = (
            Person.Gender.FEMALE
            if parent_a.gender == Person.Gender.MALE
            else Person.Gender.MALE
        )
        parent_b = self._create_person(
            tree,
            fake,
            rng,
            oldest_birth_year + rng.randint(-4, 4),
            gender=parent_b_gender,
            surname=fake.last_name(),
        )
        people.append(parent_b)
        partnerships.append(self._create_partnership(parent_a, parent_b, rng))

        for generation in range(generations - 1):
            child_count = max(
                1,
                rng.choices(
                    tuple(self.CHILDREN_RANGE),
                    weights=self.CHILDREN_WEIGHTS,
                    k=1,
                )[0],
            )

            child_year = max(
                parent_a.birth_date.year, parent_b.birth_date.year
            ) + rng.randint(24, 34)
            child_surname = rng.choice(
                (parent_a.name.rsplit(" ", 1)[-1], parent_b.name.rsplit(" ", 1)[-1])
            )
            children = [
                self._create_person(
                    tree,
                    fake,
                    rng,
                    child_year + rng.randint(-1, 1),
                    surname=child_surname,
                )
                for _ in range(child_count)
            ]
            people.extend(children)
            for child in children:
                parent_child_links.extend(
                    (
                        ParentChild(parent=parent_a, child=child),
                        ParentChild(parent=parent_b, child=child),
                    )
                )

            if generation < generations - 2:
                parent_a = rng.choice(children)
                parent_b_gender = (
                    Person.Gender.FEMALE
                    if parent_a.gender == Person.Gender.MALE
                    else Person.Gender.MALE
                )
                parent_b = self._create_person(
                    tree,
                    fake,
                    rng,
                    child_year + rng.randint(-4, 4),
                    gender=parent_b_gender,
                    surname=fake.last_name(),
                )
                people.append(parent_b)
                partnerships.append(
                    self._create_partnership(parent_a, parent_b, rng)
                )

        return people, parent_child_links, partnerships

    def _create_person(
        self, tree, fake, rng, birth_year, gender=None, surname=None
    ):
        if gender is None:
            gender = rng.choices(
                [
                    Person.Gender.MALE,
                    Person.Gender.FEMALE,
                    Person.Gender.OTHER,
                ],
                weights=[49, 49, 2],
            )[0]
        first_name_gender = (
            Person.Gender.FEMALE
            if gender == Person.Gender.FEMALE
            else Person.Gender.MALE
        )
        first_name = (
            fake.first_name_female()
            if first_name_gender == Person.Gender.FEMALE
            else fake.first_name_male()
        )
        birth_date = fake.date_between_dates(
            date_start=date(birth_year, 1, 1),
            date_end=date(birth_year, 12, 31),
        )
        return Person(
            family_tree=tree,
            name=f"{first_name} {surname or fake.last_name()}",
            gender=gender,
            birth_date=birth_date,
        )

    def _create_partnership(self, person_a, person_b, rng):
        return Partnership(
            person_a=person_a,
            person_b=person_b,
            kind=rng.choices(
                [Partnership.Kind.SPOUSE, Partnership.Kind.PARTNER],
                weights=[85, 15],
            )[0],
        )

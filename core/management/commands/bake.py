import random
from datetime import date

from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand
from django.db import transaction
from faker import Faker

from core.models import (
    FamilyTree,
    ParentChild,
    Partnership,
    Person,
    TreeShare
)

User = get_user_model()


class Command(BaseCommand):
    help = "Generate realistic sample users and family trees."

    # ---------------------------------------------------------
    # GENERAL CONFIGURATION
    # ---------------------------------------------------------

    DEFAULT_NUMBER_OF_USERS = 2
    DEFAULT_PASSWORD = "admin"

    BATCH_SIZE = 1000

    # ---------------------------------------------------------
    # FAMILY TREE CONFIGURATION
    # ---------------------------------------------------------

    FAMILY_TREES_PER_USER_RANGE = (1, 2, 3)
    FAMILY_TREES_PER_USER_WEIGHTS = (50, 25, 25)

    # Number of generations, including the original couple.
    GENERATION_RANGE = range(1, 11)

    # ---------------------------------------------------------
    # CHILDREN CONFIGURATION
    # ---------------------------------------------------------

    CHILDREN_RANGE = (0, 1, 2, 3, 4)
    CHILDREN_WEIGHTS = (15, 25, 30, 20, 10)

    # ---------------------------------------------------------
    # FAMILY PROBABILITIES
    # ---------------------------------------------------------

    CHILD_HAS_PARTNER_PROBABILITY = 0.70

    # ---------------------------------------------------------
    # AGE CONFIGURATION
    # ---------------------------------------------------------

    MIN_PARENT_AGE = 22
    MAX_PARENT_AGE = 34

    MAX_PARTNER_AGE_DIFFERENCE = 4
    OLDEST_GENERATION_AGE = 45

    # ---------------------------------------------------------
    # MANAGEMENT COMMAND
    # ---------------------------------------------------------

    def add_arguments(self, parser):
        parser.add_argument(
            "--seed",
            type=int,
            default=None,
            help="Optional seed for deterministic data generation.",
        )

    @transaction.atomic
    def handle(self, *args, **options):

        seed = options["seed"]
        if seed is None:
            seed = random.SystemRandom().getrandbits(64)

        self.identity_fake = Faker("en_GB")
        self.identity_fake.seed_instance(seed)

        self.tree_fake = Faker("en_GB")
        self.tree_fake.seed_instance(seed + 1)

        self.user_rng = random.Random(seed)

        self.stdout.write("Cleaning existing sample data...")
        self.clean_data()

        self.stdout.write("Generating users...")
        users = self.seed_users()

        self.stdout.write("Generating family trees...")
        trees = self.seed_family_trees(users)

        self.stdout.write("Generating family members...")

        total_people = 0
        total_parent_child_links = 0
        total_partnerships = 0

        for index, tree in enumerate(trees):

            tree_seed = seed + index + 2

            fake = Faker("en_GB")
            fake.seed_instance(tree_seed)

            rng = random.Random(tree_seed)

            (
                people,
                parent_child_links,
                partnerships,
            ) = self._build_tree(tree, fake, rng)

            # Save people first to obtain their primary keys.
            Person.objects.bulk_create(
                people,
                batch_size=self.BATCH_SIZE,
            )

            # Retrieve the saved people and populate their primary keys.
            saved_people = list(
                Person.objects.filter(family_tree=tree)
                .order_by("-pk")[:len(people)]
            )

            saved_people.reverse()

            for person, saved_person in zip(people, saved_people):
                person.pk = saved_person.pk

            for link in parent_child_links:
                link.parent_id = link.parent.pk
                link.child_id = link.child.pk

            # Keep partnership pairs in canonical PK order.
            for partnership in partnerships:
                partnership.person_a_id = partnership.person_a.pk
                partnership.person_b_id = partnership.person_b.pk
                if partnership.person_a_id > partnership.person_b_id:
                    (
                        partnership.person_a_id,
                        partnership.person_b_id,
                    ) = (
                        partnership.person_b_id,
                        partnership.person_a_id,
                    )

            # Save relationships.
            if parent_child_links:
                ParentChild.objects.bulk_create(
                    parent_child_links,
                    batch_size=self.BATCH_SIZE,
                )

            if partnerships:
                Partnership.objects.bulk_create(
                    partnerships,
                    batch_size=self.BATCH_SIZE,
                )

            total_people += len(people)
            total_parent_child_links += len(parent_child_links)
            total_partnerships += len(partnerships)

        self.stdout.write(
            self.style.SUCCESS(
                "\nSample data generated successfully!\n"
                f"Users: {len(users)}\n"
                f"Family trees: {len(trees)}\n"
                f"People: {total_people}\n"
                f"Parent-child relationships: {total_parent_child_links}\n"
                f"Partnerships: {total_partnerships}\n"
                f"Password: {self.DEFAULT_PASSWORD}"
            )
        )

    # ---------------------------------------------------------
    # CLEAN EXISTING DATA
    # ---------------------------------------------------------

    def clean_data(self):
        self.stdout.write("Deleting existing data...")

        ParentChild.objects.all().delete()
        Partnership.objects.all().delete()
        TreeShare.objects.all().delete()
        Person.objects.all().delete()
        FamilyTree.objects.all().delete()

        User.objects.filter(is_superuser=False).delete()

        self.stdout.write(
            self.style.SUCCESS(
                "All existing sample data deleted successfully."
            )
        )

    # ---------------------------------------------------------
    # CREATE USERS
    # ---------------------------------------------------------

    def seed_users(self):

        username_field = User.USERNAME_FIELD

        model_fields = {
            field.name
            for field in User._meta.concrete_fields
        }

        users = []
        used_usernames = set()

        password = make_password(self.DEFAULT_PASSWORD)

        for _ in range(self.DEFAULT_NUMBER_OF_USERS):

            first_name = self.identity_fake.first_name()
            last_name = self.identity_fake.last_name()

            username = (
                self.identity_fake.unique.email()
                if username_field == "email"
                else self.identity_fake.unique.user_name()
            )

            while username in used_usernames:
                username = (
                    self.identity_fake.unique.email()
                    if username_field == "email"
                    else self.identity_fake.unique.user_name()
                )

            used_usernames.add(username)

            fields = {
                username_field: username,
                "password": password,
            }

            if "first_name" in model_fields:
                fields["first_name"] = first_name

            if "last_name" in model_fields:
                fields["last_name"] = last_name

            if "email" in model_fields and username_field != "email":
                fields["email"] = f"{username}@example.com"

            users.append(User(**fields))

        User._default_manager.bulk_create(
            users,
            batch_size=self.BATCH_SIZE,
        )

        return User.objects.all()

    # ---------------------------------------------------------
    # CREATE FAMILY TREES
    # ---------------------------------------------------------

    def seed_family_trees(self, users):

        trees = []

        for user in users:

            number_of_trees = self.user_rng.choices(
                self.FAMILY_TREES_PER_USER_RANGE,
                weights=self.FAMILY_TREES_PER_USER_WEIGHTS,
                k=1,
            )[0]

            for _ in range(number_of_trees):
                trees.append(
                    FamilyTree(
                        owner=user,
                        name=f"{self.tree_fake.last_name()} Family",
                    )
                )

        FamilyTree.objects.bulk_create(
            trees,
            batch_size=self.BATCH_SIZE,
        )

        return trees

    # ---------------------------------------------------------
    # BUILD FAMILY TREE
    # ---------------------------------------------------------

    def _build_tree(self, tree, fake, rng):

        people = []
        parent_child_links = []
        partnerships = []

        generation_options = tuple(self.GENERATION_RANGE)
        generations = rng.choices(
            generation_options,
            weights=generation_options,
            k=1,
        )[0]

        current_year = date.today().year

        oldest_birth_year = (
                current_year
                - self.OLDEST_GENERATION_AGE
                - (generations - 1) * self.MAX_PARENT_AGE
        )

        # -----------------------------------------------------
        # FIRST GENERATION
        # -----------------------------------------------------

        parent_a = self.create_person(
            tree=tree,
            fake=fake,
            rng=rng,
            birth_year=oldest_birth_year,
        )

        parent_b_gender = self.get_opposite_gender(
            parent_a.gender
        )

        parent_b = self.create_person(
            tree=tree,
            fake=fake,
            rng=rng,
            birth_year=(
                    oldest_birth_year
                    + rng.randint(
                -self.MAX_PARTNER_AGE_DIFFERENCE,
                self.MAX_PARTNER_AGE_DIFFERENCE,
            )
            ),
            gender=parent_b_gender,
        )

        people.extend((parent_a, parent_b))

        partnerships.append(
            self.create_partnership(
                parent_a,
                parent_b,
                rng,
                kind=Partnership.Kind.SPOUSE,
            )
        )

        # Each tuple represents a couple.
        current_couples = [
            (parent_a, parent_b)
        ]

        # -----------------------------------------------------
        # SUBSEQUENT GENERATIONS
        # -----------------------------------------------------

        for generation in range(generations - 1):

            next_couples = []

            for parent_a, parent_b in current_couples:
                child_count = rng.choices(
                    self.CHILDREN_RANGE,
                    weights=self.CHILDREN_WEIGHTS,
                    k=1,
                )[0]

                # Calculate birth year based on both parents.
                child_birth_year = (
                        max(
                            parent_a.birth_date.year,
                            parent_b.birth_date.year,
                        )
                        + rng.randint(
                    self.MIN_PARENT_AGE,
                    self.MAX_PARENT_AGE,
                )
                )

                for _ in range(child_count):

                    # Create child with random gender.
                    child = self.create_person(
                        tree=tree,
                        fake=fake,
                        rng=rng,
                        birth_year=(
                                child_birth_year + rng.randint(-1, 1)
                        ),
                    )

                    people.append(child)

                    # Both parents are linked to the child.
                    parent_child_links.extend(
                        [
                            ParentChild(
                                parent=parent_a,
                                child=child,
                            ),
                            ParentChild(
                                parent=parent_b,
                                child=child,
                            ),
                        ]
                    )

                    # A child may remain single.
                    if (
                            rng.random()
                            >= self.CHILD_HAS_PARTNER_PROBABILITY
                    ):
                        continue

                    # Create opposite-gender partner.
                    partner_gender = self.get_opposite_gender(
                        child.gender
                    )

                    partner = self.create_person(
                        tree=tree,
                        fake=fake,
                        rng=rng,
                        birth_year=(
                                child.birth_date.year
                                + rng.randint(
                            -self.MAX_PARTNER_AGE_DIFFERENCE,
                            self.MAX_PARTNER_AGE_DIFFERENCE,
                        )
                        ),
                        gender=partner_gender,
                    )

                    people.append(partner)

                    partnerships.append(
                        self.create_partnership(
                            child,
                            partner,
                            rng,
                        )
                    )

                    # Only partnered people can have children.
                    next_couples.append(
                        (child, partner)
                    )

            current_couples = next_couples

            if not current_couples:
                break

        return (
            people,
            parent_child_links,
            partnerships,
        )

    # ---------------------------------------------------------
    # GET OPPOSITE GENDER
    # ---------------------------------------------------------

    def get_opposite_gender(self, gender):

        if gender == Person.Gender.MALE:
            return Person.Gender.FEMALE

        return Person.Gender.MALE

    # ---------------------------------------------------------
    # CREATE PERSON
    # ---------------------------------------------------------

    def create_person(
            self,
            tree,
            fake,
            rng,
            birth_year,
            gender=None,
    ):

        if gender is None:
            gender = rng.choices(
                [
                    Person.Gender.MALE,
                    Person.Gender.FEMALE,
                    Person.Gender.OTHER,
                ],
                weights=[49, 49, 2],
                k=1,
            )[0]

        first_name = (
            fake.first_name_female()
            if gender == Person.Gender.FEMALE
            else fake.first_name_male()
        )

        last_name = fake.last_name()

        birth_date = fake.date_between_dates(
            date_start=date(birth_year, 1, 1),
            date_end=date(birth_year, 12, 31),
        )

        return Person(
            family_tree=tree,
            name=f"{first_name} {last_name}",
            gender=gender,
            birth_date=birth_date,
        )

    # ---------------------------------------------------------
    # CREATE PARTNERSHIP
    # ---------------------------------------------------------

    def create_partnership(
            self,
            person_a,
            person_b,
            rng,
            kind=None,
    ):

        if kind is None:
            kind = rng.choices(
                [
                    Partnership.Kind.SPOUSE,
                    Partnership.Kind.PARTNER,
                ],
                weights=[85, 15],
                k=1,
            )[0]

        return Partnership(
            person_a=person_a,
            person_b=person_b,
            kind=kind,
        )

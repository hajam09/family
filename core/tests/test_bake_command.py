import random

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from faker import Faker

from core.management.commands.bake import Command
from core.models import FamilyTree, ParentChild, Partnership, Person


@pytest.mark.django_db
def test_bake_generates_the_configured_number_of_generations():
    user = get_user_model().objects.create_user(username="owner")
    tree = FamilyTree.objects.create(owner=user, name="Family")
    command = Command()
    command.GENERATION_RANGE = (8,)
    command.CHILDREN_RANGE = (0,)
    command.CHILDREN_WEIGHTS = (1,)
    fake = Faker("en_US")
    fake.seed_instance(42)

    people, parent_child_links, _ = command._build_tree(
        tree, fake, random.Random(42)
    )

    depths = {id(people[0]): 0, id(people[1]): 0}
    for link in parent_child_links:
        parent_depth = depths.get(id(link.parent))
        if parent_depth is not None:
            child_key = id(link.child)
            depths[child_key] = max(depths.get(child_key, 0), parent_depth + 1)

    assert max(depths.values()) == 7


@pytest.mark.django_db
def test_bake_creates_data_for_existing_and_generated_users(monkeypatch):
    monkeypatch.setattr(Command, "DEFAULT_NUMBER_OF_USERS", 3)
    existing_user = get_user_model().objects.create_user(username="existing")

    call_command("bake")

    users = get_user_model().objects.all()
    trees = FamilyTree.objects.all()
    assert users.count() == 4
    assert all(
        user.check_password("admin")
        for user in users.exclude(pk=existing_user.pk)
    )
    assert 4 <= trees.count() <= 12
    assert FamilyTree.objects.filter(owner=existing_user).exists()
    assert Person.objects.count() >= trees.count() * 2
    assert Partnership.objects.count() >= trees.count()
    assert ParentChild.objects.exists()
    assert set(Person.objects.values_list("gender", flat=True)) <= {
        Person.Gender.MALE,
        Person.Gender.FEMALE,
        Person.Gender.OTHER,
    }

    counts = (
        users.count(),
        trees.count(),
        Person.objects.count(),
        ParentChild.objects.count(),
        Partnership.objects.count(),
    )
    call_command("bake")

    assert (
        get_user_model().objects.count(),
        FamilyTree.objects.count(),
        Person.objects.count(),
        ParentChild.objects.count(),
        Partnership.objects.count(),
    ) == counts

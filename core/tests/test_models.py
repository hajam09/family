import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError

from core.models import FamilyTree, ParentChild, Partnership, Person


@pytest.fixture
def family_tree(db):
    user = get_user_model().objects.create_user(username="owner")
    return FamilyTree.objects.create(owner=user, name="Family")


@pytest.fixture
def people(db, family_tree):
    return [
        Person.objects.create(family_tree=family_tree, name=f"Person {n}")
        for n in range(8)
    ]


def test_parent_child_rejects_self_parent(people):
    link = ParentChild(parent=people[0], child=people[0])
    with pytest.raises(ValidationError, match="own parent"):
        link.full_clean()


def test_parent_child_requires_second_parent_to_be_spouse_or_partner(people):
    ParentChild.objects.create(parent=people[0], child=people[3])
    with pytest.raises(ValidationError, match="spouses or partners"):
        ParentChild(parent=people[1], child=people[3]).full_clean()

    Partnership.objects.create(
        person_a=people[0],
        person_b=people[1],
        kind=Partnership.Kind.PARTNER,
    )
    ParentChild.objects.create(parent=people[1], child=people[3])
    with pytest.raises(ValidationError, match="at most two"):
        ParentChild(parent=people[2], child=people[3]).full_clean()


def test_parent_child_allows_second_parent_when_partnership_is_recorded(people):
    ParentChild.objects.create(parent=people[0], child=people[2])
    Partnership.objects.create(
        person_a=people[1],
        person_b=people[0],
        kind=Partnership.Kind.SPOUSE,
        end_date="2020-01-01",
    )

    ParentChild.objects.create(parent=people[1], child=people[2])

    assert ParentChild.objects.filter(child=people[2]).count() == 2


def test_parent_child_rejects_duplicate(people):
    ParentChild.objects.create(parent=people[0], child=people[1])
    with pytest.raises(ValidationError, match="already exists"):
        ParentChild(parent=people[0], child=people[1]).full_clean()


def test_parent_child_rejects_cycle(people):
    ParentChild.objects.create(parent=people[0], child=people[1])
    ParentChild.objects.create(parent=people[1], child=people[2])
    with pytest.raises(ValidationError, match="cycle"):
        ParentChild(parent=people[2], child=people[0]).full_clean()


def test_partnership_normalises_and_rejects_active_duplicate(people):
    partnership = Partnership.objects.create(
        person_a=people[1], person_b=people[0], kind=Partnership.Kind.PARTNER
    )
    assert partnership.person_a_id == people[0].id
    assert partnership.person_b_id == people[1].id
    duplicate = Partnership(person_a=people[1], person_b=people[0])
    with pytest.raises(ValidationError, match="active partnership"):
        duplicate.full_clean()


def test_partnership_accepts_new_after_ended_partnership(people):
    Partnership.objects.create(
        person_a=people[0], person_b=people[1], end_date="2020-01-01"
    )
    Partnership(person_a=people[0], person_b=people[1]).full_clean()


def test_partnership_rejects_self_and_parent_child(people):
    with pytest.raises(ValidationError, match="themselves"):
        Partnership(person_a=people[0], person_b=people[0]).full_clean()
    ParentChild.objects.create(parent=people[0], child=people[1])
    with pytest.raises(ValidationError, match="parent and their child"):
        Partnership(person_a=people[1], person_b=people[0]).full_clean()


def test_relationships_cannot_cross_family_trees(people, family_tree):
    user = get_user_model().objects.create_user(username="another-owner")
    other_tree = FamilyTree.objects.create(owner=user, name="Other")
    other_person = Person.objects.create(family_tree=other_tree, name="Other person")

    with pytest.raises(ValidationError, match="same family tree"):
        ParentChild(parent=people[0], child=other_person).full_clean()
    with pytest.raises(ValidationError, match="same family tree"):
        ParentChild(parent=people[0], child=other_person).save()
    with pytest.raises(ValidationError, match="same family tree"):
        Partnership(person_a=people[0], person_b=other_person).full_clean()
    with pytest.raises(ValidationError, match="same family tree"):
        Partnership(person_a=people[0], person_b=other_person).save()

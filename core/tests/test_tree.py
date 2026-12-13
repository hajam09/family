import pytest
from django.contrib.auth import get_user_model
from django.db import connection
from django.test.utils import CaptureQueriesContext

from core.models import FamilyTree, ParentChild, Partnership, Person
from core.services.tree import build_tree


@pytest.fixture
def person_factory(db):
    user = get_user_model().objects.create_user(username="tree-owner")
    family_tree = FamilyTree.objects.create(owner=user, name="Test tree")

    def create(name):
        return Person.objects.create(family_tree=family_tree, name=name)

    return create


@pytest.mark.parametrize("up,down", [(3, 3), (0, 0)])
def test_lone_person_and_generation_limits(person_factory, up, down):
    focus = person_factory("Focus")
    tree = build_tree(focus.pk, up=up, down=down)
    assert tree["focus"] == focus.pk
    assert tree["nodes"] == [
        {
            "id": focus.pk,
            "name": "Focus",
            "gender": "",
            "birth_date": None,
            "generation": 0,
        }
    ]
    assert tree["rows"] == {0: [focus.pk]}


def test_couple_sits_in_same_row(person_factory):
    focus, spouse = person_factory("Focus"), person_factory("Spouse")
    Partnership.objects.create(person_a=focus, person_b=spouse)
    tree = build_tree(focus.pk)
    assert tree["rows"][0] == [focus.pk, spouse.pk]
    assert tree["partner_edges"] == [
        {"a": focus.pk, "b": spouse.pk, "kind": Partnership.Kind.SPOUSE}
    ]


def test_three_generations_and_limits(person_factory):
    grandparent = person_factory("Grandparent")
    parent = person_factory("Parent")
    focus = person_factory("Focus")
    child = person_factory("Child")
    grandchild = person_factory("Grandchild")
    ParentChild.objects.create(parent=grandparent, child=parent)
    ParentChild.objects.create(parent=parent, child=focus)
    ParentChild.objects.create(parent=focus, child=child)
    ParentChild.objects.create(parent=child, child=grandchild)

    full_tree = build_tree(focus.pk, up=2, down=2)
    assert full_tree["rows"] == {
        -2: [grandparent.pk],
        -1: [parent.pk],
        0: [focus.pk],
        1: [child.pk],
        2: [grandchild.pk],
    }

    tree = build_tree(focus.pk, up=1, down=1)
    assert {node["id"] for node in tree["nodes"]} == {
        parent.pk,
        focus.pk,
        child.pk,
    }
    assert tree["rows"] == {-1: [parent.pk], 0: [focus.pk], 1: [child.pk]}


def test_spouse_focus_includes_spouse_parents(person_factory):
    parent_a = person_factory("In-law A")
    parent_b = person_factory("In-law B")
    spouse = person_factory("Spouse")
    focus = person_factory("Focus")
    Partnership.objects.create(person_a=parent_a, person_b=parent_b)
    ParentChild.objects.create(parent=parent_a, child=spouse)
    ParentChild.objects.create(parent=parent_b, child=spouse)
    Partnership.objects.create(person_a=spouse, person_b=focus)

    tree = build_tree(spouse.pk)
    assert tree["rows"][-1] == [parent_a.pk, parent_b.pk]
    assert tree["rows"][0] == [spouse.pk, focus.pk]
    assert {edge["parent"] for edge in tree["parent_edges"]} == {
        parent_a.pk,
        parent_b.pk,
    }


def test_focus_partners_children_are_expanded(person_factory):
    focus = person_factory("Focus")
    partner = person_factory("Partner")
    partner_child = person_factory("Partner child")
    grandchild = person_factory("Grandchild")
    Partnership.objects.create(person_a=focus, person_b=partner)
    ParentChild.objects.create(parent=partner, child=partner_child)
    ParentChild.objects.create(parent=partner_child, child=grandchild)

    tree = build_tree(focus.pk)
    assert tree["rows"] == {
        0: [focus.pk, partner.pk],
        1: [partner_child.pk],
        2: [grandchild.pk],
    }
    assert {"parent": partner.pk, "child": partner_child.pk} in tree["parent_edges"]

    limited_tree = build_tree(focus.pk, down=0)
    assert {node["id"] for node in limited_tree["nodes"]} == {focus.pk, partner.pk}


def test_partners_of_descendants_children_are_expanded(person_factory):
    grandparent = person_factory("Grandparent")
    child = person_factory("Child")
    child_partner = person_factory("Child's partner")
    grandchild_a = person_factory("Grandchild A")
    grandchild_b = person_factory("Grandchild B")

    ParentChild.objects.create(parent=grandparent, child=child)
    Partnership.objects.create(person_a=child, person_b=child_partner)
    ParentChild.objects.create(parent=child, child=grandchild_a)
    ParentChild.objects.create(parent=child_partner, child=grandchild_b)

    tree = build_tree(grandparent.pk, up=0, down=2)

    assert tree["rows"][1] == [child.pk, child_partner.pk]
    assert set(tree["rows"][2]) == {grandchild_a.pk, grandchild_b.pk}
    assert {"parent": child_partner.pk, "child": grandchild_b.pk} in tree[
        "parent_edges"
    ]


def test_descendants_are_grouped_by_parent_couple(person_factory):
    focus = person_factory("Focus")
    child_a = person_factory("Child A")
    partner_a = person_factory("Partner A")
    child_b = person_factory("Child B")
    partner_b = person_factory("Partner B")
    grandchild_b1 = person_factory("Grandchild B1")
    grandchild_a1 = person_factory("Grandchild A1")
    grandchild_b2 = person_factory("Grandchild B2")
    grandchild_a2 = person_factory("Grandchild A2")

    ParentChild.objects.create(parent=focus, child=child_a)
    ParentChild.objects.create(parent=focus, child=child_b)
    Partnership.objects.create(person_a=child_a, person_b=partner_a)
    Partnership.objects.create(person_a=child_b, person_b=partner_b)
    for parent, child in (
        (child_b, grandchild_b1),
        (partner_b, grandchild_b1),
        (child_a, grandchild_a1),
        (partner_a, grandchild_a1),
        (child_b, grandchild_b2),
        (partner_b, grandchild_b2),
        (child_a, grandchild_a2),
        (partner_a, grandchild_a2),
    ):
        ParentChild.objects.create(parent=parent, child=child)

    tree = build_tree(focus.pk, up=0, down=2)

    assert tree["rows"][2] == [
        grandchild_a1.pk,
        grandchild_a2.pk,
        grandchild_b1.pk,
        grandchild_b2.pk,
    ]


def test_tree_query_count_does_not_grow_with_generation_depth(person_factory):
    people = [person_factory(f"Person {index}") for index in range(7)]
    for parent, child in zip(people, people[1:]):
        ParentChild.objects.create(parent=parent, child=child)

    with CaptureQueriesContext(connection) as shallow_queries:
        build_tree(people[3].pk, up=0, down=0)
    with CaptureQueriesContext(connection) as deep_queries:
        build_tree(people[3].pk, up=3, down=3)

    assert len(shallow_queries) == 4
    assert len(deep_queries) == 4

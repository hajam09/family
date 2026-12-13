from datetime import date
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from core.models import FamilyTree, ParentChild, Partnership, Person, TreeShare


@pytest.fixture(autouse=True)
def authenticated_client(client, db):
    user = get_user_model().objects.create_user(
        username="test-user", password="test-password"
    )
    client.force_login(user)
    client.test_user = user
    client.family_tree = FamilyTree.objects.create(owner=user, name="Test family")


@pytest.fixture
def people(client, db):
    return (
        Person.objects.create(family_tree=client.family_tree, name="Alex"),
        Person.objects.create(family_tree=client.family_tree, name="Jamie"),
    )


@pytest.mark.django_db
def test_family_tree_list_shows_owned_tree(client):
    response = client.get(reverse("people"))
    assert response.status_code == 200
    assert b"Test family" in response.content


def test_person_list_shows_relationship_status(client):
    family_tree = client.family_tree
    parent = Person.objects.create(family_tree=family_tree, name="Alex")
    child = Person.objects.create(family_tree=family_tree, name="Jamie")
    spouse = Person.objects.create(family_tree=family_tree, name="Morgan")
    unlinked = Person.objects.create(family_tree=family_tree, name="Taylor")
    ParentChild.objects.create(parent=parent, child=child)
    Partnership.objects.create(
        person_a=parent,
        person_b=spouse,
        kind=Partnership.Kind.SPOUSE,
    )

    response = client.get(reverse("tree_people", args=[family_tree.pk]))

    assert response.status_code == 200
    assert b"Not connected to the family tree" in response.content
    assert b"Has a parent" in response.content
    assert b"Has children" in response.content
    assert b"Has a spouse" in response.content
    assert b"Add a parent, child, or spouse to connect them." in response.content
    listed_people = {
        person.pk: person
        for person in response.context["people"]
    }
    assert listed_people[parent.pk].has_children
    assert listed_people[parent.pk].has_spouse
    assert listed_people[child.pk].has_parents
    assert listed_people[spouse.pk].has_spouse
    assert not listed_people[unlinked.pk].has_parents
    assert not listed_people[unlinked.pk].has_children
    assert not listed_people[unlinked.pk].has_spouse
    assert not listed_people[unlinked.pk].has_partner


def test_all_family_pages_require_login(client, people):
    focus, other = people
    parent_child = ParentChild.objects.create(parent=focus, child=other)
    partner = Person.objects.create(family_tree=client.family_tree, name="Morgan")
    partnership = Partnership.objects.create(person_a=focus, person_b=partner)
    protected_urls = [
        reverse("people"),
        reverse("tree_add"),
        reverse("tree_people", args=[focus.family_tree_id]),
        reverse("tree_timeline", args=[focus.family_tree_id]),
        reverse("person_add", args=[focus.family_tree_id]),
        reverse("person_bulk_add", args=[focus.family_tree_id]),
        reverse("person_edit", args=[focus.pk]),
        reverse("person_delete", args=[focus.pk]),
        reverse("tree", args=[focus.pk]),
        reverse("relationship_add", args=[focus.pk]),
        reverse("tree_share", args=[focus.family_tree_id]),
        reverse("delete_parent_child", args=[parent_child.pk]),
        reverse("delete_partnership", args=[partnership.pk]),
    ]
    client.logout()

    for url in protected_urls:
        response = client.get(url)
        assert response.status_code == 302
        assert response.url.startswith(f"{reverse('login')}?next=")


def test_trees_are_private_until_shared_and_shared_access_is_read_only(client):
    owner_tree = client.family_tree
    focus = Person.objects.create(family_tree=owner_tree, name="Alex")
    other_person = Person.objects.create(family_tree=owner_tree, name="Jamie")
    parent_child = ParentChild.objects.create(parent=focus, child=other_person)
    guest = get_user_model().objects.create_user(
        username="guest", password="guest-password"
    )
    guest_tree = FamilyTree.objects.create(owner=guest, name="Guest tree")
    guest_person = Person.objects.create(family_tree=guest_tree, name="Private person")

    assert client.get(reverse("tree_people", args=[guest_tree.pk])).status_code == 404
    assert client.get(reverse("tree", args=[guest_person.pk])).status_code == 404

    response = client.post(
        reverse("tree_share", args=[owner_tree.pk]),
        {
            "username": "guest",
            "permission": TreeShare.Permission.VIEWER,
        },
    )
    assert response.status_code == 302
    share = TreeShare.objects.get(family_tree=owner_tree, user=guest)

    client.force_login(guest)
    response = client.get(reverse("tree_people", args=[owner_tree.pk]))
    assert response.status_code == 200
    assert b"Alex" in response.content
    assert b"Add person" not in response.content
    assert client.get(reverse("tree", args=[focus.pk])).status_code == 200
    assert client.get(reverse("tree_share", args=[owner_tree.pk])).status_code == 404
    assert client.get(reverse("person_edit", args=[focus.pk])).status_code == 404
    assert client.get(reverse("person_delete", args=[focus.pk])).status_code == 404
    assert client.get(reverse("relationship_add", args=[focus.pk])).status_code == 404
    assert client.post(
        reverse("person_add", args=[owner_tree.pk]),
        {"name": "Unauthorized", "gender": "", "birth_date": ""},
    ).status_code == 404
    assert client.post(
        reverse("delete_parent_child", args=[parent_child.pk]),
        {"focus_id": focus.pk},
    ).status_code == 404
    assert client.post(
        reverse("tree_share_delete", args=[owner_tree.pk, share.pk])
    ).status_code == 404
    assert not Person.objects.filter(name="Unauthorized").exists()

    client.force_login(client.test_user)
    response = client.post(
        reverse("tree_share_delete", args=[owner_tree.pk, share.pk])
    )
    assert response.status_code == 302
    client.force_login(guest)
    assert client.get(reverse("tree_people", args=[owner_tree.pk])).status_code == 404


def test_owner_can_grant_and_change_editor_access(client):
    family_tree = client.family_tree
    focus = Person.objects.create(family_tree=family_tree, name="Alex")
    child = Person.objects.create(family_tree=family_tree, name="Jamie")
    parent_child = ParentChild.objects.create(parent=focus, child=child)
    editor = get_user_model().objects.create_user(
        username="editor", password="editor-password"
    )

    response = client.post(
        reverse("tree_share", args=[family_tree.pk]),
        {"username": editor.username, "permission": TreeShare.Permission.EDITOR},
    )
    assert response.status_code == 302
    share = TreeShare.objects.get(family_tree=family_tree, user=editor)
    assert share.permission == TreeShare.Permission.EDITOR
    response = client.get(reverse("tree_share", args=[family_tree.pk]))
    assert response.status_code == 200
    assert b"class=\"card shadow-sm h-100\"" in response.content
    assert b"class=\"list-group list-group-flush\"" in response.content
    assert b"class=\"row g-4\"" in response.content
    assert b"Can edit" in response.content
    assert b'name="permission"' in response.content

    client.force_login(editor)
    tree_people_url = reverse("tree_people", args=[family_tree.pk])
    response = client.get(tree_people_url)
    assert response.status_code == 200
    assert b"Add person" in response.content
    assert b"Add people in bulk" in response.content
    assert b"Share</a>" not in response.content

    response = client.post(
        reverse("person_add", args=[family_tree.pk]),
        {"name": "Casey", "gender": Person.Gender.OTHER, "birth_date": ""},
    )
    assert response.status_code == 302
    added_person = Person.objects.get(family_tree=family_tree, name="Casey")

    response = client.post(
        reverse("person_edit", args=[added_person.pk]),
        {"name": "Casey Updated", "gender": "", "birth_date": ""},
    )
    assert response.status_code == 302
    added_person.refresh_from_db()
    assert added_person.name == "Casey Updated"

    response = client.post(
        reverse("relationship_add", args=[focus.pk]),
        {"relation": "child", "other_person": added_person.pk},
    )
    assert response.status_code == 302
    new_link = ParentChild.objects.get(parent=added_person, child=focus)
    response = client.post(
        reverse("delete_parent_child", args=[new_link.pk]),
        {"focus_id": focus.pk},
    )
    assert response.status_code == 302
    assert not ParentChild.objects.filter(pk=new_link.pk).exists()

    response = client.post(reverse("person_delete", args=[added_person.pk]))
    assert response.status_code == 302
    assert not Person.objects.filter(pk=added_person.pk).exists()

    assert client.get(reverse("tree_share", args=[family_tree.pk])).status_code == 404
    assert client.get(reverse("tree_edit", args=[family_tree.pk])).status_code == 404
    assert client.get(reverse("tree_delete", args=[family_tree.pk])).status_code == 404

    client.force_login(client.test_user)
    response = client.post(
        reverse("tree_share_permission", args=[family_tree.pk, share.pk]),
        {"permission": TreeShare.Permission.VIEWER},
    )
    assert response.status_code == 302
    share.refresh_from_db()
    assert share.permission == TreeShare.Permission.VIEWER

    client.force_login(editor)
    assert client.get(tree_people_url).status_code == 200
    assert b"Add person" not in client.get(tree_people_url).content
    response = client.post(
        reverse("person_add", args=[family_tree.pk]),
        {"name": "Not allowed", "gender": "", "birth_date": ""},
    )
    assert response.status_code == 404
    assert not Person.objects.filter(name="Not allowed").exists()


def test_owner_can_create_multiple_trees_and_shared_user_cannot_edit(client):
    response = client.post(reverse("tree_add"), {"name": "Second tree"})
    assert response.status_code == 302
    second_tree = FamilyTree.objects.get(owner=client.test_user, name="Second tree")
    assert client.get(reverse("tree_people", args=[second_tree.pk])).status_code == 200

    another_user = get_user_model().objects.create_user(username="another")
    other_tree = FamilyTree.objects.create(owner=another_user, name="Other")
    TreeShare.objects.create(family_tree=other_tree, user=client.test_user)
    assert client.get(reverse("tree_edit", args=[other_tree.pk])).status_code == 404
    assert client.post(
        reverse("tree_delete", args=[other_tree.pk])
    ).status_code == 404


def test_login_and_logout(client):
    client.logout()
    login_url = reverse("login")
    response = client.get(login_url)
    assert response.status_code == 200
    assert b'class="form-card card shadow-sm"' in response.content

    response = client.post(
        login_url,
        {"username": "test-user", "password": "test-password"},
    )
    assert response.status_code == 302
    assert response.url == reverse("people")
    assert client.get(reverse("people")).status_code == 200

    response = client.post(reverse("logout"))
    assert response.status_code == 302
    assert response.url == reverse("login")
    assert client.get(reverse("people")).status_code == 302


def test_registration_creates_and_logs_in_user(client):
    client.logout()
    register_url = reverse("register")
    response = client.get(register_url)
    assert response.status_code == 200
    assert b'class="form-card card shadow-sm"' in response.content

    response = client.post(
        register_url,
        {
            "username": "new-user",
            "password1": "Strong-password-294!",
            "password2": "Strong-password-294!",
        },
    )
    assert response.status_code == 302
    assert response.url == reverse("people")
    assert get_user_model().objects.filter(username="new-user").exists()
    assert client.get(reverse("people")).status_code == 200


def test_registration_rejects_mismatched_passwords(client):
    client.logout()
    response = client.post(
        reverse("register"),
        {
            "username": "new-user",
            "password1": "Strong-password-294!",
            "password2": "Different-password-294!",
        },
    )
    assert response.status_code == 200
    assert "password2" in response.context["form"].errors
    assert not get_user_model().objects.filter(username="new-user").exists()


def test_authenticated_user_cannot_register_another_account(client):
    response = client.get(reverse("register"))
    assert response.status_code == 302
    assert response.url == reverse("people")
    assert get_user_model().objects.count() == 1


def test_tree_page_and_unknown_person(client, people):
    focus, _ = people
    response = client.get(reverse("tree", args=[focus.pk]))
    assert response.status_code == 200
    assert b'class="btn btn-sm btn-outline-secondary fullscreen-toggle"' in response.content
    assert b'class="btn btn-sm btn-outline-primary download-tree-png"' in response.content
    assert b'class="btn btn-sm btn-outline-secondary tree-layout-toggle"' in response.content
    assert b"Download PNG" in response.content
    assert b"Vertical layout" in response.content
    assert b"Timeline" in response.content
    assert b"Full screen" in response.content
    assert client.get(reverse("tree", args=[99999])).status_code == 404


def test_tree_page_shows_nine_generations_by_default(client):
    parent = Person.objects.create(
        family_tree=client.family_tree, name="Generation 0"
    )
    focus = parent
    for generation in range(1, 9):
        child = Person.objects.create(
            family_tree=client.family_tree, name=f"Generation {generation}"
        )
        ParentChild.objects.create(parent=parent, child=child)
        parent = child

    response = client.get(reverse("tree", args=[focus.pk]))

    assert response.status_code == 200
    assert any(row["generation"] == 8 for row in response.context["rows"])


def test_family_timeline_lists_birth_dates_by_year_and_links_people(client):
    early = Person.objects.create(
        family_tree=client.family_tree,
        name="Alex",
        birth_date=date(1980, 3, 5),
    )
    later = Person.objects.create(
        family_tree=client.family_tree,
        name="Jamie",
        birth_date=date(2001, 11, 12),
    )
    Person.objects.create(family_tree=client.family_tree, name="No birth date")

    response = client.get(reverse("tree_timeline", args=[client.family_tree.pk]))

    assert response.status_code == 200
    assert response.context["event_count"] == 2
    assert [group["year"] for group in response.context["timeline_years"]] == [
        1980,
        2001,
    ]
    assert response.content.index(b"Alex") < response.content.index(b"Jamie")
    assert reverse("tree", args=[early.pk]).encode() in response.content
    assert reverse("tree", args=[later.pk]).encode() in response.content
    assert b"No birth date" not in response.content


def test_shared_user_can_view_family_timeline_but_private_trees_are_hidden(client):
    Person.objects.create(
        family_tree=client.family_tree,
        name="Private family member",
        birth_date=date(1975, 6, 8),
    )
    guest = get_user_model().objects.create_user(username="timeline-guest")
    guest_tree = FamilyTree.objects.create(owner=guest, name="Guest family")
    TreeShare.objects.create(
        family_tree=client.family_tree,
        user=guest,
        permission=TreeShare.Permission.VIEWER,
    )

    client.force_login(guest)
    response = client.get(reverse("tree_timeline", args=[client.family_tree.pk]))
    assert response.status_code == 200
    assert b"Private family member" in response.content
    assert client.get(reverse("tree_timeline", args=[guest_tree.pk])).status_code == 200

    stranger = get_user_model().objects.create_user(username="timeline-stranger")
    client.force_login(stranger)
    assert client.get(reverse("tree_timeline", args=[client.family_tree.pk])).status_code == 404


def test_tree_displays_birth_year_and_age(client, db):
    person = Person.objects.create(
        family_tree=client.family_tree,
        name="Morgan",
        birth_date=date(2000, 12, 12),
    )
    with patch(
        "core.templatetags.person_tags.timezone.localdate",
        return_value=date(2026, 12, 11),
    ):
        response = client.get(reverse("tree", args=[person.pk]))

    assert response.status_code == 200
    assert b"2000 (25)" in response.content


def test_add_relationship_through_form(client, people):
    focus, other = people
    response = client.post(
        reverse("relationship_add", args=[focus.pk]),
        {
            "other_person": other.pk,
            "relation": "partner",
            "kind": Partnership.Kind.SPOUSE,
            "start_date": "",
        },
    )
    assert response.status_code == 302
    assert Partnership.objects.filter(person_a=focus, person_b=other).exists()


def test_invalid_relationship_shows_inline_error(client, people):
    focus, other = people
    ParentChild.objects.create(parent=focus, child=other)
    response = client.post(
        reverse("relationship_add", args=[focus.pk]),
        {
            "children": [other.pk],
            "relation": "parent",
            "kind": Partnership.Kind.SPOUSE,
        },
    )
    assert response.status_code == 200
    assert b"This parent-child relationship already exists." in response.content
    assert ParentChild.objects.count() == 1


def test_add_relationship_to_multiple_children(client, people):
    parent, other = people
    child_a = Person.objects.create(family_tree=client.family_tree, name="Casey")
    response = client.post(
        reverse("relationship_add", args=[parent.pk]),
        {
            "relation": "parent",
            "children": [other.pk, child_a.pk],
        },
    )
    assert response.status_code == 302
    assert set(
        ParentChild.objects.filter(parent=parent).values_list("child_id", flat=True)
    ) == {other.pk, child_a.pk}


def test_cannot_add_second_parent_without_partnership(client, people):
    first_parent, child = people
    second_parent = Person.objects.create(
        family_tree=client.family_tree,
        name="Second parent",
    )
    ParentChild.objects.create(parent=first_parent, child=child)

    response = client.post(
        reverse("relationship_add", args=[second_parent.pk]),
        {
            "relation": "parent",
            "children": [child.pk],
        },
    )

    assert response.status_code == 200
    assert b"A child&#x27;s parents must be spouses or partners." in response.content
    assert ParentChild.objects.filter(child=child).count() == 1


def test_can_add_second_parent_when_parents_are_partners(client, people):
    first_parent, child = people
    second_parent = Person.objects.create(
        family_tree=client.family_tree,
        name="Second parent",
    )
    ParentChild.objects.create(parent=first_parent, child=child)
    Partnership.objects.create(
        person_a=first_parent,
        person_b=second_parent,
        kind=Partnership.Kind.PARTNER,
    )

    response = client.post(
        reverse("relationship_add", args=[second_parent.pk]),
        {
            "relation": "parent",
            "children": [child.pk],
        },
    )

    assert response.status_code == 302
    assert ParentChild.objects.filter(parent=second_parent, child=child).exists()


def test_bulk_child_relationship_is_atomic_on_invalid_child(client, people):
    parent, child = people
    ParentChild.objects.create(parent=parent, child=child)
    new_child = Person.objects.create(family_tree=client.family_tree, name="New child")
    response = client.post(
        reverse("relationship_add", args=[parent.pk]),
        {
            "relation": "parent",
            "children": [child.pk, new_child.pk],
        },
    )
    assert response.status_code == 200
    assert b"This parent-child relationship already exists." in response.content
    assert not ParentChild.objects.filter(parent=parent, child=new_child).exists()


def test_relationship_page_lists_people_for_multiple_selection(client, people):
    parent, child = people
    response = client.get(reverse("relationship_add", args=[parent.pk]))
    assert response.status_code == 200
    assert b'id="id_children"' in response.content
    assert b"/static/family/relationship-form.js" in response.content
    assert b'<div id="id_children"><div>' in response.content
    assert b'id="people-search-results"' in response.content
    assert b'id="people-search-empty"' in response.content
    assert child.name.encode() in response.content
    assert f'value="{parent.pk}"'.encode() not in response.content


def test_relationship_delete_requires_post_and_removes_link(client, people):
    focus, other = people
    link = ParentChild.objects.create(parent=focus, child=other)
    url = reverse("delete_parent_child", args=[link.pk])
    assert client.get(url).status_code == 405
    response = client.post(url, {"focus_id": focus.pk})
    assert response.status_code == 302
    assert not ParentChild.objects.filter(pk=link.pk).exists()


def test_partnership_delete_requires_post(client, people):
    focus, other = people
    partnership = Partnership.objects.create(person_a=focus, person_b=other)
    url = reverse("delete_partnership", args=[partnership.pk])
    assert client.get(url).status_code == 405
    response = client.post(url, {"focus_id": focus.pk})
    assert response.status_code == 302
    assert not Partnership.objects.filter(pk=partnership.pk).exists()


@pytest.mark.django_db
def test_person_add_and_delete_use_post(client):
    response = client.post(
        reverse("person_add", args=[client.family_tree.pk]),
        {"name": "Taylor", "gender": Person.Gender.FEMALE, "birth_date": ""},
    )
    person = Person.objects.get(name="Taylor")
    assert response.status_code == 302
    delete_url = reverse("person_delete", args=[person.pk])
    assert client.get(delete_url).status_code == 200
    assert client.post(delete_url).status_code == 302
    assert not Person.objects.filter(pk=person.pk).exists()


@pytest.mark.django_db
def test_person_form_accepts_text_choice_gender(client):
    response = client.post(
        reverse("person_add", args=[client.family_tree.pk]),
        {"name": "Jordan", "gender": Person.Gender.OTHER, "birth_date": ""},
    )
    assert response.status_code == 302
    person = Person.objects.get(name="Jordan")
    assert person.gender == Person.Gender.OTHER


@pytest.mark.django_db
def test_bulk_add_creates_multiple_people(client):
    response = client.post(
        reverse("person_bulk_add", args=[client.family_tree.pk]),
        {
            "form-TOTAL_FORMS": "10",
            "form-INITIAL_FORMS": "0",
            "form-MIN_NUM_FORMS": "0",
            "form-MAX_NUM_FORMS": "10",
            "form-0-name": "Morgan",
            "form-0-gender": Person.Gender.MALE,
            "form-0-birth_date": "",
            "form-1-name": "Jordan",
            "form-1-gender": Person.Gender.FEMALE,
            "form-1-birth_date": "1994-06-12",
        },
    )
    assert response.status_code == 302
    assert Person.objects.filter(name__in=["Morgan", "Jordan"]).count() == 2


@pytest.mark.django_db
def test_bulk_add_is_atomic_when_a_row_is_invalid(client):
    response = client.post(
        reverse("person_bulk_add", args=[client.family_tree.pk]),
        {
            "form-TOTAL_FORMS": "10",
            "form-INITIAL_FORMS": "0",
            "form-MIN_NUM_FORMS": "0",
            "form-MAX_NUM_FORMS": "10",
            "form-0-name": "Valid person",
            "form-0-gender": "",
            "form-0-birth_date": "",
            "form-1-name": "Invalid person",
            "form-1-gender": "X",
            "form-1-birth_date": "",
        },
    )
    assert response.status_code == 200
    assert b"Select a valid choice" in response.content
    assert not Person.objects.exists()


@pytest.mark.django_db
def test_bulk_add_requires_at_least_one_person(client):
    response = client.post(
        reverse("person_bulk_add", args=[client.family_tree.pk]),
        {
            "form-TOTAL_FORMS": "10",
            "form-INITIAL_FORMS": "0",
            "form-MIN_NUM_FORMS": "0",
            "form-MAX_NUM_FORMS": "10",
        },
    )
    assert response.status_code == 200
    assert b"Enter at least one person." in response.content

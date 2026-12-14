from django.db import transaction
from django.db.models import Q

from core.models import ParentChild, Partnership, Person


@transaction.atomic
def import_person(
    source_person,
    destination_tree,
    include_spouses=False,
    include_children=False,
    include_descendants=False,
):
    if (
        source_person.family_tree_id == destination_tree.pk
        or source_person.family_tree.owner_id != destination_tree.owner_id
    ):
        raise ValueError("The source person must be in another tree with the same owner.")

    source_people = {source_person.pk: source_person}

    if include_spouses:
        partnerships = Partnership.objects.filter(
            person_a__family_tree_id=source_person.family_tree_id,
            person_b__family_tree_id=source_person.family_tree_id,
        )
        spouse_ids = partnerships.filter(
            person_a=source_person
        ).values_list("person_b_id", flat=True)
        spouse_ids = list(spouse_ids) + list(
            partnerships.filter(person_b=source_person).values_list(
                "person_a_id", flat=True
            )
        )
        source_people.update(Person.objects.filter(pk__in=spouse_ids).in_bulk())

    if include_descendants:
        family_tree_id = source_person.family_tree_id
        expanded_ids = set()
        parent_ids = set(source_people)
        while parent_ids:
            expanded_ids.update(parent_ids)
            child_ids = set(
                ParentChild.objects.filter(
                    parent_id__in=parent_ids,
                    parent__family_tree_id=family_tree_id,
                    child__family_tree_id=family_tree_id,
                ).values_list("child_id", flat=True)
            )
            if not child_ids:
                break

            descendant_partnerships = Partnership.objects.filter(
                person_a__family_tree_id=family_tree_id,
                person_b__family_tree_id=family_tree_id,
            ).filter(Q(person_a_id__in=child_ids) | Q(person_b_id__in=child_ids))
            partner_ids = set(
                descendant_partnerships.values_list("person_a_id", flat=True)
            ) | set(descendant_partnerships.values_list("person_b_id", flat=True))
            discovered_ids = child_ids | partner_ids
            source_people.update(
                Person.objects.filter(
                    pk__in=discovered_ids - source_people.keys()
                ).in_bulk()
            )
            parent_ids = discovered_ids - expanded_ids
    elif include_children:
        child_ids = ParentChild.objects.filter(
            parent_id__in=source_people,
            parent__family_tree_id=source_person.family_tree_id,
            child__family_tree_id=source_person.family_tree_id,
        ).values_list("child_id", flat=True)
        source_people.update(Person.objects.filter(pk__in=child_ids).in_bulk())

    imported_people = {
        source_id: Person.objects.create(
            family_tree=destination_tree,
            name=person.name,
            gender=person.gender,
            birth_date=person.birth_date,
        )
        for source_id, person in source_people.items()
    }

    if len(imported_people) > 1:
        source_ids = imported_people.keys()
        for partnership in Partnership.objects.filter(
            person_a_id__in=source_ids,
            person_b_id__in=source_ids,
        ):
            Partnership.objects.create(
                person_a=imported_people[partnership.person_a_id],
                person_b=imported_people[partnership.person_b_id],
                kind=partnership.kind,
                start_date=partnership.start_date,
                end_date=partnership.end_date,
            )

        for relationship in ParentChild.objects.filter(
            parent_id__in=source_ids,
            child_id__in=source_ids,
        ):
            ParentChild.objects.create(
                parent=imported_people[relationship.parent_id],
                child=imported_people[relationship.child_id],
            )

    return imported_people[source_person.pk]

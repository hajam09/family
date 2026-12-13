from collections import defaultdict

from core.models import ParentChild, Partnership, Person


def build_tree(focus_id, up=3, down=3):
    focus = Person.objects.get(pk=focus_id)
    family_tree_id = focus.family_tree_id
    parent_ids_by_child = defaultdict(list)
    child_ids_by_parent = defaultdict(list)
    for parent_id, child_id in ParentChild.objects.values_list(
        "parent_id", "child_id"
    ).filter(
        parent__family_tree_id=family_tree_id,
        child__family_tree_id=family_tree_id,
    ):
        parent_ids_by_child[child_id].append(parent_id)
        child_ids_by_parent[parent_id].append(child_id)

    partnership_rows = list(
        Partnership.objects.filter(
            person_a__family_tree_id=family_tree_id,
            person_b__family_tree_id=family_tree_id,
        ).values_list("person_a_id", "person_b_id", "kind")
    )
    partnerships_by_person = defaultdict(list)
    for person_a_id, person_b_id, kind in partnership_rows:
        partnership = (person_a_id, person_b_id, kind)
        partnerships_by_person[person_a_id].append(partnership)
        partnerships_by_person[person_b_id].append(partnership)

    generations = {focus.pk: 0}
    parent_edges = []
    generation_frontier = {focus.pk}

    for generation in range(1, max(0, up) + 1):
        next_frontier = set()
        for child_id in generation_frontier:
            for parent_id in parent_ids_by_child[child_id]:
                parent_edges.append({"parent": parent_id, "child": child_id})
                if parent_id not in generations:
                    generations[parent_id] = -generation
                    next_frontier.add(parent_id)
        generation_frontier = next_frontier
        if not generation_frontier:
            break

    generation_frontier = {focus.pk}
    for person_a_id, person_b_id, _ in partnerships_by_person[focus.pk]:
        partner_id = person_b_id if person_a_id == focus.pk else person_a_id
        generations[partner_id] = 0
        generation_frontier.add(partner_id)

    for generation in range(1, max(0, down) + 1):
        for person_id in tuple(generation_frontier):
            for person_a_id, person_b_id, _ in partnerships_by_person[person_id]:
                partner_id = person_b_id if person_a_id == person_id else person_a_id
                if partner_id not in generations:
                    generations[partner_id] = generation - 1
                if generations[partner_id] == generation - 1:
                    generation_frontier.add(partner_id)

        next_frontier = set()
        for parent_id in generation_frontier:
            for child_id in child_ids_by_parent[parent_id]:
                parent_edges.append({"parent": parent_id, "child": child_id})
                if child_id not in generations:
                    generations[child_id] = generation
                    next_frontier.add(child_id)
        generation_frontier = next_frontier
        if not generation_frontier:
            break

    expanded_people = set(generations)
    partner_edges = []
    seen_partnerships = set()
    for person_a_id, person_b_id, kind in partnership_rows:
        if person_a_id not in expanded_people and person_b_id not in expanded_people:
            continue
        anchor_id = person_a_id if person_a_id in expanded_people else person_b_id
        partner_id = person_b_id if anchor_id == person_a_id else person_a_id
        if partner_id not in generations:
            generations[partner_id] = generations[anchor_id]
        pair = (person_a_id, person_b_id)
        if pair not in seen_partnerships:
            partner_edges.append(
                {"a": person_a_id, "b": person_b_id, "kind": kind}
            )
            seen_partnerships.add(pair)

    people = Person.objects.in_bulk(list(generations))

    rows = defaultdict(list)
    for person_id, generation in generations.items():
        rows[generation].append(person_id)

    partner_by_person = defaultdict(list)
    for edge in partner_edges:
        partner_by_person[edge["a"]].append(edge["b"])
        partner_by_person[edge["b"]].append(edge["a"])

    ordered_rows = {}
    ordered_groups = {}
    for generation, person_ids in rows.items():
        remaining = set(person_ids)
        ordered = []
        groups = []
        for person_id in sorted(person_ids):
            if person_id not in remaining:
                continue
            ordered.append(person_id)
            remaining.remove(person_id)
            group = [person_id]
            for partner_id in sorted(partner_by_person[person_id]):
                if partner_id in remaining and generations[partner_id] == generation:
                    ordered.append(partner_id)
                    remaining.remove(partner_id)
                    group.append(partner_id)
                    break
            groups.append(group)
        ordered_rows[generation] = ordered
        ordered_groups[generation] = groups

    for generation in sorted(g for g in ordered_rows if g > 0):
        parent_units = {}
        for unit, group in enumerate(ordered_groups.get(generation - 1, [])):
            for parent_id in group:
                parent_units[parent_id] = unit

        original_positions = {
            person_id: index
            for index, person_id in enumerate(ordered_rows[generation])
        }

        def parent_group_key(group):
            return tuple(
                sorted(
                    {
                        parent_units[parent_id]
                        for child_id in group
                        for parent_id in parent_ids_by_child[child_id]
                        if generations.get(parent_id) == generation - 1
                        and parent_id in parent_units
                    }
                )
            )

        ordered_groups[generation].sort(
            key=lambda group: (
                parent_group_key(group),
                min(original_positions[person_id] for person_id in group),
            )
        )
        ordered_rows[generation] = [
            person_id
            for group in ordered_groups[generation]
            for person_id in group
        ]

    return {
        "focus": focus.pk,
        "nodes": [
            {
                "id": person_id,
                "name": person.name,
                "gender": person.gender,
                "birth_date": person.birth_date,
                "generation": generations[person_id],
            }
            for person_id, person in people.items()
        ],
        "parent_edges": parent_edges,
        "partner_edges": partner_edges,
        "rows": ordered_rows,
    }

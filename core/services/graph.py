from core.models import ParentChild


def is_ancestor(ancestor_id, person_id):
    """Return whether ancestor_id is among person_id's ancestors."""
    visited = set()
    frontier = {person_id}
    while frontier:
        current = frontier - visited
        if not current:
            return False
        visited.update(current)
        parent_ids = set(
            ParentChild.objects.filter(child_id__in=current).values_list(
                "parent_id", flat=True
            )
        )
        if ancestor_id in parent_ids:
            return True
        frontier = parent_ids
    return False

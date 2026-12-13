from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q


class FamilyTree(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="family_trees", on_delete=models.CASCADE)
    name = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("name", "pk")

    def __str__(self):
        return self.name


class TreeShare(models.Model):
    class Permission(models.TextChoices):
        VIEWER = "viewer", "Can view"
        EDITOR = "editor", "Can edit"

    family_tree = models.ForeignKey(FamilyTree, related_name="shares", on_delete=models.CASCADE)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="shared_family_trees", on_delete=models.CASCADE)
    permission = models.CharField(max_length=10, choices=Permission.choices, default=Permission.VIEWER)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("family_tree", "user"), name="unique_family_tree_share"
            )
        ]
        ordering = ("user__username",)

    def clean(self):
        super().clean()
        if self.family_tree_id and self.user_id and self.family_tree.owner_id == self.user_id:
            raise ValidationError({"user": "The owner already has access."})

    def __str__(self):
        return f"{self.family_tree} shared with {self.user}"

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)


class Person(models.Model):
    class Gender(models.TextChoices):
        MALE = 'MALE', 'Male'
        FEMALE = 'FEMALE', 'Female'
        OTHER = 'OTHER', 'Other'

    family_tree = models.ForeignKey( FamilyTree, related_name="people", on_delete=models.CASCADE )
    name = models.CharField(max_length=100)
    gender = models.CharField(max_length=6, choices=Gender.choices, blank=True)
    birth_date = models.DateField(null=True, blank=True)

    def __str__(self):
        return self.name


class ParentChild(models.Model):
    parent = models.ForeignKey( Person, related_name="child_links", on_delete=models.CASCADE )
    child = models.ForeignKey( Person, related_name="parent_links", on_delete=models.CASCADE )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("parent", "child"), name="unique_parent_child"
            ),
            models.CheckConstraint(
                condition=~Q(parent=models.F("child")), name="person_not_own_parent"
            ),
        ]

    def clean(self):
        super().clean()
        errors = {}
        if self.parent_id and self.child_id:
            if self.parent_id == self.child_id:
                errors["child"] = "A person cannot be their own parent."
            else:
                parent = Person.objects.only("family_tree_id").get(pk=self.parent_id)
                child = Person.objects.only("family_tree_id").get(pk=self.child_id)
                if parent.family_tree_id != child.family_tree_id:
                    errors["child"] = "People must belong to the same family tree."
                duplicate = ParentChild.objects.filter(
                    parent_id=self.parent_id, child_id=self.child_id
                )
                if self.pk:
                    duplicate = duplicate.exclude(pk=self.pk)
                if duplicate.exists():
                    errors["child"] = "This parent-child relationship already exists."

                parents = ParentChild.objects.filter(child_id=self.child_id)
                if self.pk:
                    parents = parents.exclude(pk=self.pk)
                existing_parent_ids = list(
                    parents.values_list("parent_id", flat=True)
                )
                if len(existing_parent_ids) >= 2:
                    errors["child"] = "A child can have at most two parents."
                elif (
                    len(existing_parent_ids) == 1
                    and self.parent_id not in existing_parent_ids
                ):
                    existing_parent_id = existing_parent_ids[0]
                    co_parents = Q(
                        person_a_id=self.parent_id,
                        person_b_id=existing_parent_id,
                    ) | Q(
                        person_a_id=existing_parent_id,
                        person_b_id=self.parent_id,
                    )
                    if not Partnership.objects.filter(co_parents).exists():
                        errors["child"] = (
                            "A child's parents must be spouses or partners."
                        )

                from core.services.graph import is_ancestor

                if is_ancestor(self.child_id, self.parent_id):
                    errors["parent"] = "This relationship would create a core cycle."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.parent} is parent of {self.child}"


class Partnership(models.Model):
    class Kind(models.TextChoices):
        SPOUSE = "spouse", "Spouse"
        PARTNER = "partner", "Partner"

    person_a = models.ForeignKey(Person, related_name="+", on_delete=models.CASCADE)
    person_b = models.ForeignKey(Person, related_name="+", on_delete=models.CASCADE)
    kind = models.CharField(
        max_length=10, choices=Kind.choices, default=Kind.SPOUSE
    )
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=~Q(person_a=models.F("person_b")),
                name="partnership_people_differ",
            ),
            models.UniqueConstraint(
                fields=("person_a", "person_b"),
                condition=Q(end_date__isnull=True),
                name="unique_active_partnership",
            ),
        ]

    def clean(self):
        super().clean()
        errors = {}
        if self.person_a_id and self.person_b_id:
            if self.person_a_id == self.person_b_id:
                errors["person_b"] = "A person cannot partner with themselves."
            else:
                person_a = Person.objects.only("family_tree_id").get(
                    pk=self.person_a_id
                )
                person_b = Person.objects.only("family_tree_id").get(
                    pk=self.person_b_id
                )
                if person_a.family_tree_id != person_b.family_tree_id:
                    errors["person_b"] = (
                        "People must belong to the same family tree."
                    )
                low, high = sorted((self.person_a_id, self.person_b_id))
                pair = Q(person_a_id=low, person_b_id=high) | Q(
                    person_a_id=high, person_b_id=low
                )
                existing = Partnership.objects.filter(pair, end_date__isnull=True)
                if self.pk:
                    existing = existing.exclude(pk=self.pk)
                if self.end_date is None and existing.exists():
                    errors["person_b"] = "This pair already has an active partnership."

                if ParentChild.objects.filter(
                        Q(parent_id=self.person_a_id, child_id=self.person_b_id)
                        | Q(parent_id=self.person_b_id, child_id=self.person_a_id)
                ).exists():
                    errors["person_b"] = (
                        "A parent and their child cannot be partners."
                    )
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if self.person_a_id and self.person_b_id and self.person_a_id > self.person_b_id:
            self.person_a_id, self.person_b_id = self.person_b_id, self.person_a_id
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.person_a} and {self.person_b}"

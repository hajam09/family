from django import forms
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django.forms import BaseModelFormSet, modelformset_factory

from core.models import FamilyTree, ParentChild, Partnership, Person, TreeShare


class FamilyTreeForm(forms.ModelForm):
    class Meta:
        model = FamilyTree
        fields = ("name",)


class ShareTreeForm(forms.Form):
    username = forms.CharField(max_length=150, label="Username")
    permission = forms.ChoiceField(
        choices=TreeShare.Permission.choices,
        initial=TreeShare.Permission.VIEWER,
        label="Access",
    )

    def __init__(self, *args, family_tree, **kwargs):
        self.family_tree = family_tree
        super().__init__(*args, **kwargs)

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        user_model = get_user_model()
        username_field = user_model.USERNAME_FIELD
        try:
            user = user_model._default_manager.get(**{username_field: username})
        except user_model.DoesNotExist:
            raise ValidationError("No account has that username.") from None
        if user.pk == self.family_tree.owner_id:
            raise ValidationError("The owner already has access to this tree.")
        if TreeShare.objects.filter(family_tree=self.family_tree, user=user).exists():
            raise ValidationError("This tree is already shared with that user.")
        self.shared_user = user
        return username

    def save(self):
        if not self.is_valid():
            raise ValueError("Cannot save an invalid share form.")
        return TreeShare.objects.create(
            family_tree=self.family_tree,
            user=self.shared_user,
            permission=self.cleaned_data["permission"],
        )


class TreeSharePermissionForm(forms.ModelForm):
    class Meta:
        model = TreeShare
        fields = ("permission",)


class PersonForm(forms.ModelForm):
    class Meta:
        model = Person
        fields = ("name", "gender", "birth_date")
        widgets = {"birth_date": forms.DateInput(attrs={"type": "date"})}


class PersonImportChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, person):
        return f"{person.name} — {person.family_tree.name}"


class ImportPersonForm(forms.Form):
    person = PersonImportChoiceField(
        queryset=Person.objects.none(),
        label="Person to import",
        empty_label="Select a person",
    )
    include_spouses_and_children = forms.ChoiceField(
        choices=(
            ("person_only", "Import this person only"),
            ("with_spouse", "Import this person and their spouse"),
            (
                "with_spouse_and_children",
                "Import this person and their spouse and their children",
            ),
            (
                "with_spouse_and_descendants",
                "Import this person, their spouse, and all their descendants",
            ),
        ),
        initial="person_only",
        widget=forms.RadioSelect,
        label="What would you like to import?",
    )

    def __init__(self, *args, family_tree, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["person"].queryset = (
            Person.objects.filter(
                family_tree__owner_id=family_tree.owner_id
            )
            .exclude(family_tree=family_tree)
            .select_related("family_tree")
            .order_by("family_tree__name", "name", "pk")
        )


class BasePersonBulkFormSet(BaseModelFormSet):
    def clean(self):
        super().clean()
        if any(self.errors):
            return
        if not any(form.has_changed() for form in self.forms):
            raise ValidationError("Enter at least one person.")


PersonBulkFormSet = modelformset_factory(
    Person,
    form=PersonForm,
    formset=BasePersonBulkFormSet,
    extra=10,
    max_num=10,
    validate_max=True,
)


class RelationshipForm(forms.Form):
    RELATION_CHOICES = [
        ("parent", "is parent of"),
        ("child", "is child of"),
        ("partner", "is partner/spouse of"),
    ]

    other_person = forms.ModelChoiceField(
        queryset=Person.objects.none(), label="Other person", required=False
    )
    children = forms.ModelMultipleChoiceField(
        queryset=Person.objects.none(),
        label="Children",
        required=False,
        widget=forms.CheckboxSelectMultiple,
    )
    relation = forms.ChoiceField(choices=RELATION_CHOICES)
    kind = forms.ChoiceField(
        choices=Partnership.Kind.choices,
        initial=Partnership.Kind.SPOUSE,
        required=False,
    )
    start_date = forms.DateField(
        required=False, widget=forms.DateInput(attrs={"type": "date"})
    )

    def __init__(self, *args, focus_person, **kwargs):
        self.focus_person = focus_person
        super().__init__(*args, **kwargs)
        people = Person.objects.filter(
            family_tree_id=focus_person.family_tree_id
        ).exclude(pk=focus_person.pk).order_by("name", "pk")
        self.fields["other_person"].queryset = people
        self.fields["children"].queryset = people

    def clean(self):
        cleaned_data = super().clean()
        relation = cleaned_data.get("relation")
        if not relation:
            return cleaned_data

        if relation == "parent":
            children = cleaned_data.get("children")
            if not children:
                self.add_error("children", "Select at least one child.")
                return cleaned_data
            self.instances = [
                ParentChild(parent=self.focus_person, child=child)
                for child in children
            ]
            for instance in self.instances:
                try:
                    instance.full_clean()
                except ValidationError as error:
                    field_errors = (
                        error.error_dict.values()
                        if hasattr(error, "error_dict")
                        else [error.error_list]
                    )
                    for errors in field_errors:
                        for field_error in errors:
                            self.add_error("children", field_error.message)
            return cleaned_data

        other = cleaned_data.get("other_person")
        if not other:
            self.add_error("other_person", "Select a person.")
            return cleaned_data

        if relation == "child":
            instance = ParentChild(parent=other, child=self.focus_person)
        else:
            instance = Partnership(
                person_a=self.focus_person,
                person_b=other,
                kind=cleaned_data.get("kind") or Partnership.Kind.SPOUSE,
                start_date=cleaned_data.get("start_date"),
            )
        self.instances = [instance]
        try:
            instance.full_clean()
        except ValidationError as error:
            if hasattr(error, "error_dict"):
                for field_errors in error.error_dict.values():
                    for field_error in field_errors:
                        self.add_error("other_person", field_error.message)
            else:
                self.add_error("other_person", error)
        return cleaned_data

    def save(self):
        if not hasattr(self, "instances") or self.errors:
            raise ValueError("Cannot save an invalid relationship form.")
        with transaction.atomic():
            for instance in self.instances:
                instance.save()
        return self.instances

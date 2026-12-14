from itertools import groupby

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import transaction
from django.db.models import Count, F, Q
from django.http import HttpResponseNotAllowed
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.views import View
from django.views.generic import CreateView, DeleteView, FormView, ListView, UpdateView

from core.forms import (
    FamilyTreeForm,
    ImportPersonForm,
    PersonBulkFormSet,
    PersonForm,
    RelationshipForm,
    ShareTreeForm,
    TreeSharePermissionForm,
)
from core.models import FamilyTree, ParentChild, Partnership, Person, TreeShare
from core.services.import_people import import_person
from core.services.tree import build_tree


class RegistrationView(FormView):
    template_name = "core/register.html"
    form_class = UserCreationForm
    success_url = reverse_lazy("people")

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect("people")
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        user = form.save()
        login(self.request, user)
        messages.success(self.request, "Your account has been created.")
        return super().form_valid(form)


def accessible_trees(user):
    return FamilyTree.objects.filter(
        Q(owner=user) | Q(shares__user=user)
    ).distinct()


def get_owned_tree(user, tree_id):
    return get_object_or_404(FamilyTree, pk=tree_id, owner=user)


def editable_trees(user):
    return FamilyTree.objects.filter(
        Q(owner=user)
        | Q(
            shares__user=user,
            shares__permission=TreeShare.Permission.EDITOR,
        )
    ).distinct()


def get_editable_tree(user, tree_id):
    return get_object_or_404(editable_trees(user), pk=tree_id)


def can_edit_tree(user, family_tree):
    return family_tree.owner_id == user.pk or TreeShare.objects.filter(
        family_tree=family_tree,
        user=user,
        permission=TreeShare.Permission.EDITOR,
    ).exists()


class FamilyTreeListView(LoginRequiredMixin, ListView):
    model = FamilyTree
    template_name = "core/tree_list.html"
    context_object_name = "trees"

    def get_queryset(self):
        return accessible_trees(self.request.user).select_related("owner")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["owned_trees"] = FamilyTree.objects.filter(
            owner=self.request.user
        ).annotate(people_count=Count("people")).order_by("name", "pk")
        context["shared_shares"] = TreeShare.objects.filter(
            user=self.request.user
        ).select_related("family_tree", "family_tree__owner")
        return context


class FamilyTreeOverviewView(LoginRequiredMixin, View):
    def get(self, request, tree_pk):
        family_tree = get_object_or_404(
            accessible_trees(request.user), pk=tree_pk
        )
        focus = (
            Person.objects.filter(family_tree=family_tree)
            .annotate(
                parent_count=Count("parent_links", distinct=True),
                child_count=Count("child_links", distinct=True),
            )
            .order_by("parent_count", "-child_count", "pk")
            .first()
        )
        if focus is None:
            return redirect("tree_people", tree_pk=family_tree.pk)
        return redirect(f"{reverse('tree', args=[focus.pk])}?whole=1")


class FamilyTreeCreateView(LoginRequiredMixin, CreateView):
    model = FamilyTree
    form_class = FamilyTreeForm
    template_name = "core/family_tree_form.html"

    def form_valid(self, form):
        form.instance.owner = self.request.user
        response = super().form_valid(form)
        messages.success(self.request, f"Created {self.object.name}.")
        return response

    def get_success_url(self):
        return reverse("tree_people", args=[self.object.pk])


class FamilyTreeUpdateView(LoginRequiredMixin, UpdateView):
    model = FamilyTree
    form_class = FamilyTreeForm
    template_name = "core/family_tree_form.html"

    def get_queryset(self):
        return FamilyTree.objects.filter(owner=self.request.user)

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f"Updated {self.object.name}.")
        return response

    def get_success_url(self):
        return reverse("tree_people", args=[self.object.pk])


class FamilyTreeDeleteView(LoginRequiredMixin, DeleteView):
    model = FamilyTree
    template_name = "core/family_tree_confirm_delete.html"
    success_url = reverse_lazy("people")

    def get_queryset(self):
        return FamilyTree.objects.filter(owner=self.request.user)

    def form_valid(self, form):
        name = self.object.name
        response = super().form_valid(form)
        messages.success(self.request, f"Deleted {name} and its family data.")
        return response


class TreePeopleView(LoginRequiredMixin, ListView):
    model = Person
    template_name = "core/person_list.html"
    context_object_name = "people"

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        self.family_tree = get_object_or_404(
            accessible_trees(request.user), pk=kwargs["tree_pk"]
        )
        self.can_manage = can_edit_tree(request.user, self.family_tree)
        return super().dispatch(request, *args, **kwargs)

    def get_queryset(self):
        queryset = Person.objects.filter(family_tree=self.family_tree).order_by(
            "name", "pk"
        )
        query = self.request.GET.get("q", "").strip()
        return queryset.filter(name__icontains=query) if query else queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(
            family_tree=self.family_tree,
            can_manage=self.can_manage,
            is_owner=self.family_tree.owner_id == self.request.user.pk,
            query=self.request.GET.get("q", ""),
        )
        return context




class TreeTimelineView(LoginRequiredMixin, View):
    template_name = "core/tree_timeline.html"

    def get(self, request, tree_pk):
        family_tree = get_object_or_404(
            accessible_trees(request.user), pk=tree_pk
        )
        people = list(
            Person.objects.filter(
                family_tree=family_tree,
                birth_date__isnull=False,
            ).order_by("birth_date", "name", "pk")
        )
        timeline_years = [
            {"year": year, "events": list(events)}
            for year, events in groupby(people, key=lambda person: person.birth_date.year)
        ]
        return render(
            request,
            self.template_name,
            {
                "family_tree": family_tree,
                "timeline_years": timeline_years,
                "event_count": len(people),
            },
        )


class PersonCreateView(LoginRequiredMixin, CreateView):
    model = Person
    form_class = PersonForm
    template_name = "core/person_form.html"

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        self.family_tree = get_editable_tree(request.user, kwargs["tree_pk"])
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        form.instance.family_tree = self.family_tree
        messages.success(self.request, f"Added {form.instance.name}.")
        return super().form_valid(form)

    def form_invalid(self, form):
        messages.error(self.request, "Please correct the errors below.")
        return super().form_invalid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["family_tree"] = self.family_tree
        return context

    def get_success_url(self):
        return reverse("tree", args=[self.object.pk])


class PersonBulkCreateView(LoginRequiredMixin, View):
    template_name = "core/person_bulk_form.html"

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        self.family_tree = get_editable_tree(request.user, kwargs["tree_pk"])
        return super().dispatch(request, *args, **kwargs)

    def get(self, request, tree_pk):
        formset = PersonBulkFormSet(queryset=Person.objects.none())
        return render(
            request,
            self.template_name,
            {"formset": formset, "family_tree": self.family_tree},
        )

    def post(self, request, tree_pk):
        formset = PersonBulkFormSet(request.POST, queryset=Person.objects.none())
        if formset.is_valid():
            with transaction.atomic():
                people = formset.save(commit=False)
                for person in people:
                    person.family_tree = self.family_tree
                    person.save()
            messages.success(request, f"Added {len(people)} people.")
            return redirect("tree_people", tree_pk=self.family_tree.pk)
        messages.error(request, "Please correct the errors below.")
        return render(
            request,
            self.template_name,
            {"formset": formset, "family_tree": self.family_tree},
        )


class PersonImportView(LoginRequiredMixin, View):
    template_name = "core/person_import.html"

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        self.family_tree = get_owned_tree(request.user, kwargs["tree_pk"])
        return super().dispatch(request, *args, **kwargs)

    def get(self, request, tree_pk):
        form = ImportPersonForm(family_tree=self.family_tree)
        return render(
            request,
            self.template_name,
            {
                "form": form,
                "family_tree": self.family_tree,
                "has_import_sources": form.fields["person"].queryset.exists(),
            },
        )

    def post(self, request, tree_pk):
        form = ImportPersonForm(request.POST, family_tree=self.family_tree)
        if form.is_valid():
            imported_person = import_person(
                form.cleaned_data["person"],
                self.family_tree,
                include_spouses=form.cleaned_data["include_spouses_and_children"]
                in {
                    "with_spouse",
                    "with_spouse_and_children",
                    "with_spouse_and_descendants",
                },
                include_children=form.cleaned_data["include_spouses_and_children"]
                == "with_spouse_and_children",
                include_descendants=form.cleaned_data["include_spouses_and_children"]
                == "with_spouse_and_descendants",
            )
            messages.success(request, f"Imported {imported_person.name}.")
            return redirect("tree", pk=imported_person.pk)
        messages.error(request, "Please correct the import details below.")
        return render(
            request,
            self.template_name,
            {
                "form": form,
                "family_tree": self.family_tree,
                "has_import_sources": form.fields["person"].queryset.exists(),
            },
        )


class PersonUpdateView(LoginRequiredMixin, UpdateView):
    model = Person
    form_class = PersonForm
    template_name = "core/person_form.html"

    def get_queryset(self):
        return Person.objects.filter(
            family_tree__in=editable_trees(self.request.user)
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["family_tree"] = self.object.family_tree
        return context

    def form_valid(self, form):
        messages.success(self.request, f"Updated {form.instance.name}.")
        return super().form_valid(form)

    def form_invalid(self, form):
        messages.error(self.request, "Please correct the errors below.")
        return super().form_invalid(form)

    def get_success_url(self):
        return reverse("tree", args=[self.object.pk])


class PersonDeleteView(LoginRequiredMixin, DeleteView):
    model = Person
    template_name = "core/confirm_delete.html"

    def get_queryset(self):
        return Person.objects.filter(
            family_tree__in=editable_trees(self.request.user)
        )

    def get_success_url(self):
        return reverse("tree_people", args=[self.object.family_tree_id])

    def form_valid(self, form):
        name = self.object.name
        response = super().form_valid(form)
        messages.success(self.request, f"Deleted {name}.")
        return response


class TreeView(LoginRequiredMixin, View):
    template_name = "core/tree.html"

    def get(self, request, pk):
        focus = get_object_or_404(
            Person.objects.filter(family_tree__in=accessible_trees(request.user)),
            pk=pk,
        )
        family_tree = focus.family_tree
        can_manage = can_edit_tree(request.user, family_tree)
        whole_tree = request.GET.get("whole") == "1"
        if whole_tree:
            depth = family_tree.people.count()
            up = down = depth
        else:
            up = self._depth(request.GET.get("up", 9))
            down = self._depth(request.GET.get("down", 9))
        tree = build_tree(focus.pk, up=up, down=down)
        nodes = {node["id"]: node for node in tree["nodes"]}

        partner_kinds = {}
        for edge in tree["partner_edges"]:
            partner_kinds[frozenset((edge["a"], edge["b"]))] = edge["kind"]

        rows = []
        for generation in sorted(tree["rows"]):
            ids = tree["rows"][generation]
            remaining = set(ids)
            groups = []
            for person_id in ids:
                if person_id not in remaining:
                    continue
                remaining.remove(person_id)
                partner_id = next(
                    (
                        other_id
                        for other_id in ids
                        if other_id in remaining
                        and frozenset((person_id, other_id)) in partner_kinds
                    ),
                    None,
                )
                group = {"people": [nodes[person_id]], "kind": None}
                if partner_id is not None:
                    remaining.remove(partner_id)
                    group["people"].append(nodes[partner_id])
                    group["kind"] = partner_kinds[
                        frozenset((person_id, partner_id))
                    ]
                groups.append(group)
            if generation == 0:
                label = "You / Focus"
            elif generation == -1:
                label = "Parents"
            elif generation == -2:
                label = "Grandparents"
            elif generation == 1:
                label = "Children"
            elif generation < 0:
                label = f"Ancestors ({abs(generation)} generations)"
            else:
                label = f"Generation {generation}"
            rows.append(
                {"generation": generation, "label": label, "groups": groups}
            )

        relationships = []
        parent_links = ParentChild.objects.filter(
            child=focus, parent__family_tree=family_tree
        ).select_related("parent")
        for link in parent_links:
            relationships.append(
                {
                    "person": link.parent,
                    "label": "Parent",
                    "delete_url": reverse("delete_parent_child", args=[link.pk]),
                }
            )
        child_links = ParentChild.objects.filter(
            parent=focus, child__family_tree=family_tree
        ).select_related("child")
        for link in child_links:
            relationships.append(
                {
                    "person": link.child,
                    "label": "Child",
                    "delete_url": reverse("delete_parent_child", args=[link.pk]),
                }
            )
        partnerships = Partnership.objects.filter(
            (Q(person_a=focus) | Q(person_b=focus))
            & Q(person_a__family_tree=family_tree)
            & Q(person_b__family_tree=family_tree)
        ).select_related("person_a", "person_b")
        for partnership in partnerships:
            partner = (
                partnership.person_b
                if partnership.person_a_id == focus.pk
                else partnership.person_a
            )
            relationships.append(
                {
                    "person": partner,
                    "label": partnership.get_kind_display(),
                    "delete_url": reverse(
                        "delete_partnership", args=[partnership.pk]
                    ),
                }
            )

        more_up, more_down = min(9, up + 1), min(9, down + 1)
        fewer_up, fewer_down = max(0, up - 1), max(0, down - 1)
        return render(
            request,
            self.template_name,
            {
                "focus": focus,
                "family_tree": family_tree,
                "can_manage": can_manage,
                "tree": tree,
                "rows": rows,
                "relationships": relationships,
                "up": up,
                "down": down,
                "whole_tree": whole_tree,
                "more_url": f"?up={more_up}&down={more_down}",
                "fewer_url": f"?up={fewer_up}&down={fewer_down}",
            },
        )

    @staticmethod
    def _depth(value):
        try:
            return max(0, min(9, int(value)))
        except (TypeError, ValueError):
            return 3


class RelationshipCreateView(LoginRequiredMixin, View):
    template_name = "core/relationship_form.html"

    def get_focus(self, request, pk):
        return get_object_or_404(
            Person.objects.filter(
                family_tree__in=editable_trees(request.user)
            ),
            pk=pk,
        )

    def get(self, request, pk):
        focus = self.get_focus(request, pk)
        form = RelationshipForm(focus_person=focus)
        return render(
            request,
            self.template_name,
            {"form": form, "focus": focus, "family_tree": focus.family_tree},
        )

    def post(self, request, pk):
        focus = self.get_focus(request, pk)
        form = RelationshipForm(request.POST, focus_person=focus)
        if form.is_valid():
            form.save()
            messages.success(request, "Relationship added.")
            return redirect("tree", pk=focus.pk)
        messages.error(request, "Please correct the relationship errors below.")
        return render(
            request,
            self.template_name,
            {"form": form, "focus": focus, "family_tree": focus.family_tree},
        )


class RelationshipDeleteView(LoginRequiredMixin, View):
    model = None
    focus_field = None

    def get(self, request, pk):
        return HttpResponseNotAllowed(["POST"])

    def get_relationship(self, request, pk):
        raise NotImplementedError

    def post(self, request, pk):
        relationship = self.get_relationship(request, pk)
        default_focus = getattr(relationship, self.focus_field)
        focus_id = request.POST.get("focus_id")
        if focus_id and Person.objects.filter(
            pk=focus_id, family_tree=default_focus.family_tree
        ).exists():
            default_focus_id = focus_id
        else:
            default_focus_id = default_focus.pk
        relationship.delete()
        messages.success(request, "Relationship removed.")
        return redirect("tree", pk=default_focus_id)


class ParentChildDeleteView(RelationshipDeleteView):
    model = ParentChild
    focus_field = "child"

    def get_relationship(self, request, pk):
        return get_object_or_404(
            ParentChild.objects.filter(
                parent__family_tree__in=editable_trees(request.user),
                child__family_tree=F("parent__family_tree"),
            ),
            pk=pk,
        )


class PartnershipDeleteView(RelationshipDeleteView):
    model = Partnership
    focus_field = "person_a"

    def get_relationship(self, request, pk):
        return get_object_or_404(
            Partnership.objects.filter(
                person_a__family_tree__in=editable_trees(request.user),
                person_b__family_tree=F("person_a__family_tree"),
            ),
            pk=pk,
        )


class TreeShareView(LoginRequiredMixin, View):
    template_name = "core/tree_share.html"

    def get_tree(self, request, tree_pk):
        return get_owned_tree(request.user, tree_pk)

    def get(self, request, tree_pk):
        family_tree = self.get_tree(request, tree_pk)
        form = ShareTreeForm(family_tree=family_tree)
        shares = family_tree.shares.select_related("user")
        return render(
            request,
            self.template_name,
            {
                "family_tree": family_tree,
                "form": form,
                "shares": shares,
                "permission_choices": TreeShare.Permission.choices,
            },
        )

    def post(self, request, tree_pk):
        family_tree = self.get_tree(request, tree_pk)
        form = ShareTreeForm(request.POST, family_tree=family_tree)
        if form.is_valid():
            share = form.save()
            messages.success(
                request, f"Shared {family_tree.name} with {share.user.username}."
            )
            return redirect("tree_share", tree_pk=family_tree.pk)
        messages.error(request, "Please correct the errors below.")
        return render(
            request,
            self.template_name,
            {
                "family_tree": family_tree,
                "form": form,
                "shares": family_tree.shares.select_related("user"),
                "permission_choices": TreeShare.Permission.choices,
            },
        )


class TreeShareDeleteView(LoginRequiredMixin, View):
    def post(self, request, tree_pk, share_pk):
        family_tree = get_owned_tree(request.user, tree_pk)
        share = get_object_or_404(
            TreeShare, pk=share_pk, family_tree=family_tree
        )
        username = share.user.get_username()
        share.delete()
        messages.success(request, f"Removed {username}'s access.")
        return redirect("tree_share", tree_pk=family_tree.pk)


class TreeSharePermissionUpdateView(LoginRequiredMixin, View):
    def post(self, request, tree_pk, share_pk):
        family_tree = get_owned_tree(request.user, tree_pk)
        share = get_object_or_404(
            TreeShare, pk=share_pk, family_tree=family_tree
        )
        form = TreeSharePermissionForm(request.POST, instance=share)
        if form.is_valid():
            form.save()
            messages.success(
                request,
                f"Updated {share.user.username}'s access to "
                f"{share.get_permission_display()}.",
            )
        else:
            messages.error(request, "Select a valid access level.")
        return redirect("tree_share", tree_pk=family_tree.pk)

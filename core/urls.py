from django.urls import path

from core import views

urlpatterns = [
    path("", views.FamilyTreeListView.as_view(), name="people"),
    path("trees/add/", views.FamilyTreeCreateView.as_view(), name="tree_add"),
    path(
        "trees/<int:tree_pk>/",
        views.TreePeopleView.as_view(),
        name="tree_people",
    ),
    path(
        "trees/<int:tree_pk>/view/",
        views.FamilyTreeOverviewView.as_view(),
        name="tree_overview",
    ),
    path(
        "trees/<int:tree_pk>/timeline/",
        views.TreeTimelineView.as_view(),
        name="tree_timeline",
    ),
    path("trees/<int:pk>/edit/", views.FamilyTreeUpdateView.as_view(), name="tree_edit"),
    path(
        "trees/<int:pk>/delete/",
        views.FamilyTreeDeleteView.as_view(),
        name="tree_delete",
    ),
    path(
        "trees/<int:tree_pk>/share/",
        views.TreeShareView.as_view(),
        name="tree_share",
    ),
    path(
        "trees/<int:tree_pk>/shares/<int:share_pk>/delete/",
        views.TreeShareDeleteView.as_view(),
        name="tree_share_delete",
    ),
    path(
        "trees/<int:tree_pk>/shares/<int:share_pk>/permission/",
        views.TreeSharePermissionUpdateView.as_view(),
        name="tree_share_permission",
    ),
    path(
        "trees/<int:tree_pk>/people/add/",
        views.PersonCreateView.as_view(),
        name="person_add",
    ),
    path(
        "trees/<int:tree_pk>/people/bulk-add/",
        views.PersonBulkCreateView.as_view(),
        name="person_bulk_add",
    ),
    path(
        "trees/<int:tree_pk>/people/import/",
        views.PersonImportView.as_view(),
        name="person_import",
    ),
    path("people/<int:pk>/edit/", views.PersonUpdateView.as_view(), name="person_edit"),
    path(
        "people/<int:pk>/delete/",
        views.PersonDeleteView.as_view(),
        name="person_delete",
    ),
    path("tree/<int:pk>/", views.TreeView.as_view(), name="tree"),
    path(
        "tree/<int:pk>/relationship/add/",
        views.RelationshipCreateView.as_view(),
        name="relationship_add",
    ),
    path(
        "relationships/parent-child/<int:pk>/delete/",
        views.ParentChildDeleteView.as_view(),
        name="delete_parent_child",
    ),
    path(
        "relationships/partnership/<int:pk>/delete/",
        views.PartnershipDeleteView.as_view(),
        name="delete_partnership",
    ),
]

from django.contrib import admin

from core.models import FamilyTree, ParentChild, Partnership, Person, TreeShare

admin.site.register(FamilyTree)
admin.site.register(Person)
admin.site.register(ParentChild)
admin.site.register(Partnership)
admin.site.register(TreeShare)

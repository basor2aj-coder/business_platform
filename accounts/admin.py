from typing import cast

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from .models import Business, User


@admin.register(Business)
class BusinessAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "service_area", "created_at")
    search_fields = ("name", "slug")


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    # django-stubs types UserAdmin.fieldsets as possibly None; Django's actual
    # default is always a populated tuple, so this cast is safe.
    fieldsets = cast(tuple, DjangoUserAdmin.fieldsets) + (
        ("Business", {"fields": ("business", "role", "phone_number")}),
    )
    list_display = ("username", "email", "business", "role", "is_staff")
    list_filter = ("business", "role", "is_staff")

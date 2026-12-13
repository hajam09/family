from django import template
from django.utils import timezone

register = template.Library()


@register.filter
def age(birth_date):
    if not birth_date:
        return ""
    today = timezone.localdate()
    years = today.year - birth_date.year
    if (today.month, today.day) < (birth_date.month, birth_date.day):
        years -= 1
    return years

"""Utility helpers for persona progression scoring.

Each function encapsulates the rules for translating nested progress models into a
numerical score. They are used by dashboards and analytics surfaces to present a
simple breakdown of a user's progress through the will → meaning → knowledge →
wisdom hierarchy. Keeping the logic here ensures any scoring tweaks happen in a
single, well-documented location.
"""

from django.contrib.auth.models import AbstractBaseUser

from .models import Knowledge, Meaning, Will, Wisdom


def calculate_will(user: AbstractBaseUser) -> int:
    """Return the cumulative will score for ``user``.

    The helper counts all ``Will`` records owned by the user that have at least one
    associated ``Meaning`` and have not been soft-deleted. Each completed will is
    worth ten points, reflecting that it anchors the subsequent meaning/knowledge
    hierarchy.
    """

    completed_wills = (
        Will.objects.filter(user=user, meanings__isnull=False).distinct().count()
    )
    return completed_wills * 10


def calculate_meaning(user: AbstractBaseUser) -> int:
    """Return the meaning score for ``user``.

    Meanings cascade from wills and only count when they reference at least one
    knowledge entry. Each qualifying meaning yields five points, striking a balance
    between breadth (number of wills) and depth (knowledge captured for each will).
    """

    completed_meanings = (
        Meaning.objects.filter(will__user=user, knowledge__isnull=False)
        .distinct()
        .count()
    )
    return completed_meanings * 5


def calculate_knowledge(user: AbstractBaseUser) -> int:
    """Return the knowledge score for ``user``.

    Knowledge entries contribute three points each once they contain at least one
    wisdom entry. The weighting encourages filling in practical insights (wisdom)
    rather than leaving knowledge as an empty shell.
    """

    completed_knowledge = (
        Knowledge.objects.filter(meaning__will__user=user, wisdom__isnull=False)
        .distinct()
        .count()
    )
    return completed_knowledge * 3


def calculate_wisdom(user: AbstractBaseUser) -> int:
    """Return the wisdom score for ``user``.

    Each wisdom entry is valued at two points and rolls up through knowledge → meaning
    → will relationships. Because wisdom is the most granular layer, it has the
    smallest individual weight, but numerous entries can dramatically improve the
    aggregate persona score.
    """

    completed_wisdom = Wisdom.objects.filter(
        knowledge__meaning__will__user=user
    ).count()
    return completed_wisdom * 2

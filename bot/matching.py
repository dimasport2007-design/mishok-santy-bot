from __future__ import annotations

import secrets
from typing import Sequence

MIN_PARTICIPANTS = 3


class DrawError(ValueError):
    """Raised when Secret Santa draw cannot be performed."""


def create_assignments(participant_ids: Sequence[int]) -> dict[int, int]:
    """Generate Secret Santa giver -> receiver assignments.

    Uses a cryptographically shuffled single cycle so that:
    - Nobody is assigned to themselves.
    - Every participant gives once and receives once.
    - Every other participant is equally likely to be assigned (uniform 1/(n-1)).
    - No mutual 2-person loops (A <-> B) occur when n >= 3.
    """
    unique_ids = list(dict.fromkeys(participant_ids))
    if len(unique_ids) != len(participant_ids):
        raise DrawError("Список учасників містить дублікати.")

    if len(unique_ids) < MIN_PARTICIPANTS:
        raise DrawError(
            f"Для жеребкування потрібно щонайменше {MIN_PARTICIPANTS} учасники."
        )

    rng = secrets.SystemRandom()
    rng.shuffle(unique_ids)

    n = len(unique_ids)
    return {unique_ids[i]: unique_ids[(i + 1) % n] for i in range(n)}

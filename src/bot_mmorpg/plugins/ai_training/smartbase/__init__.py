"""AutoTeach Smart Base: optional general "eyes" per type of game.

A Smart Base is only a starting point for training a new AutoTeach model; it never
answers anything by itself and is never used for predictions. Everything here is
additive: when a plan has no ``base_model`` the trainer runs exactly as before.
Smart Base models: Apache-2.0, author Ruslan Magana Vsevolodovna (ruslanmv.com).
See docs/genre-base-models.md.
"""

from .schemas import (  # noqa: F401
    AUTHOR,
    FAMILIES,
    LICENSE,
    NETWORKS,
    BaseRefError,
    validate_ref,
)

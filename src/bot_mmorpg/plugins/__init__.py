"""Optional BOT-MMORPG-AI plugins.

Plugins are opt-in. Importing this package has no side effects: no device is
opened, no network call is made and nothing is trained until a caller asks.

- ``platform_bridge``: capability-based platform connectors, frame sources and
  the isolated research simulator (observation only for real platforms).
- ``ai_training``: Premium AutoTeach -- typed plans, safe datasets, bounded
  training on the existing PyTorch trainer, independent evaluation, rollback
  and offline export into ModelHub as a review-only candidate.
"""

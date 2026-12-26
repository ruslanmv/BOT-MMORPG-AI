"""AI Mission Manager: give the AI a mission (farm, fight, travel), let it try within limits, check the result.

Parts: ``world`` (a small MMORPG test world we run ourselves), ``spec`` (the mission and its limits), ``memory``
(progress that survives a crash or a failed try), ``skills`` (cooldowns and what to press in a fight), ``navigation``
(waypoints, paths, getting unstuck), ``policies`` (teacher, simple players, trained models), ``manager`` (runs the
tries, recovers, checks rewards) and ``report`` (completion rate, speed, help needed). Guide: docs/ai-mission-manager.md.
"""

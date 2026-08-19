"""Hypothesis profiles.

    python3 -m pytest                              500 examples per property
    HYPOTHESIS_PROFILE=thorough python3 -m pytest  5000, for a real hunt
    HYPOTHESIS_PROFILE=quick python3 -m pytest     50, for a fast inner loop
"""

import os

from hypothesis import HealthCheck, settings

COMMON = {"deadline": None, "suppress_health_check": [HealthCheck.too_slow]}

settings.register_profile("quick", max_examples=50, **COMMON)
settings.register_profile("default", max_examples=500, **COMMON)
settings.register_profile("thorough", max_examples=5000, **COMMON)

settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "default"))

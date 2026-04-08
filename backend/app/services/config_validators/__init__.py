"""Validation functions for SRMF config patches.

Each validator takes the current config dict and the patch, then raises
ValueError with a human-readable message if the patch would produce an
invalid configuration.
"""

from app.services.config_validators.risk_framework import validate_risk_framework_patch
from app.services.config_validators.entity_resolution import validate_entity_resolution_patch
from app.services.config_validators.source_catalog import validate_source_catalog_patch
from app.services.config_validators.prompts import validate_prompts_patch

__all__ = [
    "validate_risk_framework_patch",
    "validate_entity_resolution_patch",
    "validate_source_catalog_patch",
    "validate_prompts_patch",
]

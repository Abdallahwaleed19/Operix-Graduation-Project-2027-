"""Registry mapping provider names and safety tasks to concrete classes."""
from typing import Dict, Type

from AI.adapters.fall_adapter import FallAdapter
from AI.adapters.fire_adapter import FireAdapter
from AI.adapters.person_tracking_adapter import PersonTrackingAdapter
from AI.adapters.ppe_adapter import PPEAdapter
from AI.adapters.safety_violation_adapter import SafetyViolationAdapter
from AI.inference.base_model import BaseModelProvider, BaseSafetyAdapter
from AI.providers.mock_provider import MockSafetyProvider
from AI.providers.ultralytics_provider import UltralyticsProvider

PROVIDER_REGISTRY: Dict[str, Type[BaseModelProvider]] = {
    "mock": MockSafetyProvider,
    "ultralytics": UltralyticsProvider,
}

ADAPTER_REGISTRY: Dict[str, Type[BaseSafetyAdapter]] = {
    "ppe": PPEAdapter,
    "person_tracking": PersonTrackingAdapter,
    "fall": FallAdapter,
    "fire": FireAdapter,
    "safety_violation": SafetyViolationAdapter,
}

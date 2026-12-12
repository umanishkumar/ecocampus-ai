"""Smart campus energy calculations, what-if modeling, and schedule optimization."""

from energy.api import room_power, what_if
from energy.calculator import (
    calculate_campus_energy,
    calculate_device_energy,
    calculate_room_energy,
    energy_from_readings,
)
from energy.optimizer import merge_small_classes, optimize_schedule, spread_heavy_loads

__all__ = [
    "room_power",
    "what_if",
    "calculate_device_energy",
    "calculate_room_energy",
    "calculate_campus_energy",
    "energy_from_readings",
    "spread_heavy_loads",
    "merge_small_classes",
    "optimize_schedule",
]

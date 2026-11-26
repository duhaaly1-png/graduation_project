"""
Validated input contracts for UniMate Smart Timetable.

Preferences are adapted from the original personal
CP-SAT timetable optimizer.
"""

from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)


# --------------------------------------------------
# Supported optimization modes
# --------------------------------------------------

OptimizationMode = Literal[
    "current_courses",
    "recommended_courses",
]


# --------------------------------------------------
# Supported scheduling preferences
# --------------------------------------------------

PreferredPeriod = Literal[
    "Morning",
    "Afternoon",
    "Evening",
    "Any",
]

ScheduleDensity = Literal[
    "compact",
    "balanced",
    "spread",
]

AcademicDay = Literal[
    "Sunday",
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
]


DAY_ORDER = [
    "Sunday",
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
]

DEFAULT_TARGET_CREDITS = 18
MAX_PLANNING_CREDITS = 21


# --------------------------------------------------
# Student preference profile
# --------------------------------------------------

class PreferenceProfile(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
    )

    preferred_period: PreferredPeriod = "Any"

    preferred_days_off: list[AcademicDay] = Field(
        default_factory=list,
        max_length=5,
    )

    density: ScheduleDensity = "balanced"

    target_credits: int | None = Field(
        default=None,
        ge=1,
        le=MAX_PLANNING_CREDITS,
    )

    allow_group_mixing: bool = True

    excluded_section_ids: list[str] = Field(
        default_factory=list,
    )

    @field_validator("preferred_days_off")
    @classmethod
    def validate_days_off(cls, days):

        if len(days) != len(set(days)):

            raise ValueError(
                "Preferred days off must not contain duplicates."
            )

        return sorted(
            days,
            key=DAY_ORDER.index,
        )

    @field_validator("excluded_section_ids")
    @classmethod
    def validate_excluded_sections(cls, section_ids):

        normalized_ids = [
            section_id.strip()
            for section_id in section_ids
        ]

        if any(
            not section_id
            for section_id in normalized_ids
        ):

            raise ValueError(
                "Excluded section IDs must not be empty."
            )

        if len(normalized_ids) != len(set(normalized_ids)):

            raise ValueError(
                "Excluded section IDs must not contain duplicates."
            )

        return sorted(normalized_ids)


# --------------------------------------------------
# Personal timetable optimization request
# --------------------------------------------------

class PersonalOptimizationRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
    )

    mode: OptimizationMode = "current_courses"

    preferences: PreferenceProfile = Field(
        default_factory=PreferenceProfile,
    )

    @model_validator(mode="after")
    def validate_mode_preferences(self):

        if (
            self.mode == "current_courses"
            and self.preferences.target_credits is not None
        ):

            raise ValueError(
                "Target credits cannot be specified when "
                "optimizing current academic enrollments."
            )

        return self
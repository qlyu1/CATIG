"""Versioned nuclease rules used by candidate enumeration."""

from __future__ import annotations

from dataclasses import dataclass

from app.design.models import Nuclease
from app.design.profile import NUCLEASE_PROFILE_ID


@dataclass(frozen=True)
class NucleaseProfile:
    """The sequence and cut-site rules for one supported nuclease/PAM pair."""

    id: str
    nuclease: Nuclease
    pam: str
    spacer_length: int
    pam_length: int
    plus_cut_offset: int
    minus_cut_offset: int

    @property
    def window_length(self) -> int:
        return self.spacer_length + self.pam_length


SPCAS9_NGG = NucleaseProfile(
    id=NUCLEASE_PROFILE_ID,
    nuclease=Nuclease.SPCAS9,
    pam="NGG",
    spacer_length=20,
    pam_length=3,
    plus_cut_offset=17,
    minus_cut_offset=6,
)

NUCLEASE_PROFILES: tuple[NucleaseProfile, ...] = (SPCAS9_NGG,)


def profile_for(nuclease: Nuclease | str, *, profile_id: str | None = None) -> NucleaseProfile:
    normalized = nuclease if isinstance(nuclease, Nuclease) else Nuclease(nuclease)
    for profile in NUCLEASE_PROFILES:
        if profile.nuclease is normalized and (profile_id is None or profile.id == profile_id):
            return profile
    raise ValueError(f"no nuclease profile is registered for: {normalized.value}")

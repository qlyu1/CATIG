"""Frozen scientific profile metadata shared by API, worker and result manifests."""

from dataclasses import dataclass

PROFILE_ID = "vivo-sgrna-v2"
PROFILE_VERSION = "0.6.1"
PROFILE_OUTPUT_SCHEMA_VERSION = "1.3"
PROFILE_STATUS = "approved"
CRISPRITZ_VERSION = "2.6.6"
CFD_MODEL = "CFD"
MAX_MISMATCHES = 3

# Component identifiers are deliberately plain strings.  They are stable
# provenance values, not import paths or user-editable plugin names.
NUCLEASE_PROFILE_ID = "spcas9-ngg-v1"
CANDIDATE_GENERATOR_ID = "spcas9-ngg-candidate-generator-v1"
ACTIVITY_MODEL_CRISPRI = "crispri-tss-position-proxy-v1"
ACTIVITY_MODEL_CRISPRA = "crispra-tss-position-proxy-v1"
ACTIVITY_MODEL_KO = "ko-cds-function-proxy-v1"
OFF_TARGET_ENGINE_ID = "crispritz-2.6.6-seed-v1"
SPECIFICITY_MODEL_ID = "cfd-v1"
SELECTION_POLICY_ID = "balanced-library-selection-v2"


@dataclass(frozen=True)
class FrozenAlgorithmProfile:
    id: str = PROFILE_ID
    version: str = PROFILE_VERSION
    status: str = PROFILE_STATUS
    output_schema_version: str = PROFILE_OUTPUT_SCHEMA_VERSION
    crispritz_version: str = CRISPRITZ_VERSION
    cfd_model: str = CFD_MODEL
    maximum_mismatches: int = MAX_MISMATCHES
    tss_selection_policy: str = "fantom-independent-generic-fallback-v3"
    nuclease_profile_id: str = NUCLEASE_PROFILE_ID
    candidate_generator_id: str = CANDIDATE_GENERATOR_ID
    off_target_engine_id: str = OFF_TARGET_ENGINE_ID
    specificity_model_id: str = SPECIFICITY_MODEL_ID
    selection_policy_id: str = SELECTION_POLICY_ID
    supported_modes: tuple[str, ...] = ("CRISPRi", "CRISPRa", "CRISPR-KO")
    activity_model_ids: tuple[tuple[str, str], ...] = (
        ("CRISPRi", ACTIVITY_MODEL_CRISPRI),
        ("CRISPRa", ACTIVITY_MODEL_CRISPRA),
        ("CRISPR-KO", ACTIVITY_MODEL_KO),
    )

    def component_map_for(self, mode: str) -> dict[str, str]:
        if mode not in self.supported_modes:
            raise ValueError(f"algorithm profile does not support mode: {mode}")
        try:
            activity_id = dict(self.activity_model_ids)[mode]
        except KeyError as error:
            raise ValueError(f"algorithm profile has no activity model for mode: {mode}") from error
        return {
            "nuclease_profile": self.nuclease_profile_id,
            "candidate_generator": self.candidate_generator_id,
            "activity_model": activity_id,
            "off_target_engine": self.off_target_engine_id,
            "specificity_model": self.specificity_model_id,
            "selection_policy": self.selection_policy_id,
        }


PROFILE = FrozenAlgorithmProfile()

ALGORITHM_PROFILES: dict[tuple[str, str], FrozenAlgorithmProfile] = {
    (PROFILE.id, PROFILE.version): PROFILE,
}


def algorithm_profile_for(profile_id: str, profile_version: str) -> FrozenAlgorithmProfile:
    """Resolve an approved immutable profile for a pipeline run."""

    try:
        return ALGORITHM_PROFILES[(profile_id, profile_version)]
    except KeyError as error:
        raise ValueError(f"algorithm profile is not available: {profile_id}@{profile_version}") from error

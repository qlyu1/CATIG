from app.design.models import AlgorithmProfileReference
from app.design.profile import PROFILE, algorithm_profile_for


def test_approved_profile_metadata_is_single_source_of_truth() -> None:
    reference = AlgorithmProfileReference()

    assert reference.id == PROFILE.id
    assert reference.version == PROFILE.version
    assert PROFILE.status == "approved"
    assert PROFILE.output_schema_version == "1.3"
    assert PROFILE.crispritz_version == "2.6.6"
    assert PROFILE.maximum_mismatches == 3


def test_profile_resolver_rejects_unapproved_versions() -> None:
    assert algorithm_profile_for(PROFILE.id, PROFILE.version) is PROFILE

    try:
        algorithm_profile_for(PROFILE.id, "9.9.9")
    except ValueError as error:
        assert "algorithm profile is not available" in str(error)
    else:
        raise AssertionError("an unapproved profile must not be executable")

from __future__ import annotations

from study1.formal_projection import formal_readiness
from study1.instruments import instrument_for, load_instrument_catalog
from study1.shared_artifacts import validate_shared_content


def test_formative_catalog_captures_resync_and_woz_measures():
    catalog = load_instrument_catalog(formative=True)

    comprehension = instrument_for(
        catalog, "COMPREHENSION_MEASUREMENT", "principal"
    )
    post = instrument_for(catalog, "POST_SURVEY", "teammate_1")

    assert comprehension["instrument_definition_id"] == "trip-comprehension-v1"
    assert "readiness_to_rejoin" in [item["item_id"] for item in comprehension["items"]]
    assert {"woz_belief", "woz_reason"} <= {
        item["item_id"] for item in post["items"]
    }


def test_formative_kickoff_must_end_before_delegation_configuration():
    snapshot = {
        "phase": "PRE_VOTE",
        "task_definition_id": "resync-weekend-trip",
        "completion": {
            "pre_individual:principal": True,
            "pre_individual:teammate_1": True,
            "pre_individual:teammate_2": True,
        },
    }

    readiness = formal_readiness(snapshot)
    assert "kickoff_meeting_ended" in readiness["missing_prerequisites"]

    snapshot["completion"]["kickoff_meeting_ended"] = True
    assert formal_readiness(snapshot)["missing_prerequisites"] == []


def test_formative_followup_normalizes_complete_travel_itinerary():
    session = {"task_definition_id": "resync-weekend-trip"}
    content = {
        "destination": "Nearby city",
        "transport": "Train",
        "lodging": "Central hotel",
        "activities": ["Museum", "Riverside walk"],
        "team_meal": "Saturday dinner",
        "total_budget": "CNY 3000",
        "per_person_budget": "CNY 1000",
        "confirmed_items": ["Train"],
        "tentative_items": ["Hotel"],
        "unresolved_items": ["Dinner venue"],
        "confirmation_owners": {"P": "Hotel"},
        "responsibility_assignments": {"T1": "Book train"},
        "change_authority": "Budget changes require all three people",
    }

    normalized = validate_shared_content("followup_task", session, content)

    assert normalized["activities"] == ["Museum", "Riverside walk"]
    assert normalized["confirmation_owners"] == {"P": "Hotel"}
    assert normalized["responsibility_assignments"] == {"T1": "Book train"}

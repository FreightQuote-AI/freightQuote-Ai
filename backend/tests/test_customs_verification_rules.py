from types import SimpleNamespace

from app.services.customs_service import CustomsService


def test_destination_country_is_part_of_canonical_shipment_validation_values():
    shipment = SimpleNamespace(
        destination_country="Netherlands", cargo_description="Woven fabric",
        country_of_origin="India", declared_hs_code="520811", cargo_weight=12000,
        container_quantity=1,
    )
    values = CustomsService._shipment_required_values(shipment)
    assert values["destination_country"] == "Netherlands"
    assert CustomsService._missing_required_fields(values, ["destination_country"]) == []


def test_missing_requirements_are_incomplete_and_not_a_document_failure():
    approved = SimpleNamespace(review_status="APPROVED", processing_status="EXTRACTION_UNAVAILABLE")
    result = CustomsService._verification_status([approved], ["Packing List"], [], [], "VERIFIED")
    assert result == "Incomplete"


def test_approved_document_with_unavailable_extraction_keeps_approval():
    approved = SimpleNamespace(review_status="APPROVED", processing_status="EXTRACTION_UNAVAILABLE")
    result = CustomsService._verification_status([approved], [], [], [], "VERIFIED")
    assert result == "Passed"


def test_hs_code_absent_from_reference_is_not_declared_invalid():
    class EmptyQuery:
        def filter(self, *_args, **_kwargs):
            return self

        def first(self):
            return None

    class EmptySession:
        def query(self, *_args, **_kwargs):
            return EmptyQuery()

    result = CustomsService.verify_hs(EmptySession(), "999999", "Textile goods")
    assert result["status"] == "NOT_FOUND_IN_REFERENCE"
    assert "does not establish" in result["evidence"]

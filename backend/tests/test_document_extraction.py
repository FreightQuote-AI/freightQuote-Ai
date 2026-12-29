from pathlib import Path

import pytest

from app.services.document_extraction import extract_document, extract_fields


@pytest.mark.parametrize(("kind", "text", "expected"), [
    ("Commercial Invoice", "Invoice No: CI-2048\nInvoice Date: 2026-12-10\nSeller: Harbor Export Ltd\nInvoice Total: USD 4,250.00\nCountry of Origin: India\nQuantity: 12\nGross Weight: 820 kg",
     {"invoice_number": "CI-2048", "invoice_date": "2026-12-10", "total_value": "USD 4,250.00", "exporter": "Harbor Export Ltd", "country_of_origin": "India", "quantity": "12", "weight_kg": "820"}),
    ("Bill of Lading", "B/L No: BL-99821\nShipper: Harbor Export Ltd\nConsignee: North Star Imports\nVessel: MV Example\nPort of Loading: Chennai\nPort of Discharge: Rotterdam\nPackages: 12\nGross Weight: 820 kg",
     {"bl_number": "BL-99821", "shipper": "Harbor Export Ltd", "consignee": "North Star Imports", "vessel": "MV Example", "port_of_loading": "Chennai", "port_of_discharge": "Rotterdam", "package_count": "12", "gross_weight_kg": "820", "quantity": "12", "weight_kg": "820"}),
    ("Certificate of Origin", "Certificate No: COO-442\nCountry of Origin: India\nExporter: Harbor Export Ltd\nImporter: North Star Imports\nGoods Description: Cotton fabrics",
     {"certificate_number": "COO-442", "country_of_origin": "India", "exporter": "Harbor Export Ltd", "importer": "North Star Imports", "goods_description": "Cotton fabrics"}),
    ("Packing List", "Packing List No: PL-501\nShipper: Harbor Export Ltd\nConsignee: North Star Imports\nPackages: 12\nGross Weight: 820 kg\nNet Weight: 790 kg\nDescription: Cotton fabrics",
     {"packing_list_number": "PL-501", "shipper": "Harbor Export Ltd", "consignee": "North Star Imports", "package_count": "12", "quantity": "12", "weight_kg": "820", "gross_weight_kg": "820", "net_weight_kg": "790", "goods_description": "Cotton fabrics"}),
])
def test_extracts_category_supported_fields_without_inference(kind, text, expected):
    fields = extract_fields(text, kind)
    assert fields == expected
    assert "hs_code" not in fields


def test_persists_field_provenance_without_inventing_confidence(tmp_path):
    path = tmp_path / "invoice.txt"
    path.write_text("Invoice No: CI-2048", encoding="utf-8")
    result = extract_document(path, "Commercial Invoice", "text/plain")
    assert result["fields"]["invoice_number"] == "CI-2048"
    field = result["field_results"]["invoice_number"]
    assert field["source_document"] == "invoice.txt"
    assert field["extraction_status"] == "EXTRACTED"
    assert field["confidence"] is None
    assert field["validation_result"]["status"] == "NOT_VALIDATED"
    assert field["review_status"] == "PENDING"


def test_document_category_does_not_scan_unrelated_labels():
    fields = extract_fields("Invoice No: CI-2048\nPort of Loading: Chennai", "Packing List")
    assert "invoice_number" not in fields
    assert "port_of_loading" not in fields


def test_empty_scanned_text_remains_unavailable_and_manual_reviewable(tmp_path):
    path = tmp_path / "empty.txt"
    path.write_text("", encoding="utf-8")
    result = extract_document(path, "Bill of Lading", "text/plain")
    assert result["status"] == "EXTRACTION_UNAVAILABLE"
    assert result["fields"] == {}
    assert result["confidence"] is None

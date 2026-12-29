from __future__ import annotations

import csv
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.config import BASE_DIR
from app.models.customs import CustomsAuditEntry, CustomsRule, CustomsRuleVersion, CustomsShipmentAssessment, HsCodeCatalog
from app.models.shipment import ShipmentRequest
from app.models.shipment_document import ShipmentDocument
from app.models.user import User, UserRole
from app.services.notification_service import NotificationService


class CustomsService:
    DEFAULT_RULE = {
        "rule_code": "GENERAL_EXPORT_DOCUMENTS",
        "title": "General export document checklist",
        "description": "Internal starting checklist. Destination and cargo specific rules should be reviewed by an authorized administrator.",
        "mandatory_documents_json": [],
        "mandatory_fields_json": ["destination_country", "cargo_description", "country_of_origin", "declared_hs_code"],
        "restricted_keywords_json": [],
    }

    @staticmethod
    def _audit(db: Session, action: str, actor: User | None, shipment_id: str | None = None,
               document_id: str | None = None, rule_id: str | None = None,
               previous: Any = None, new: Any = None, notes: str | None = None) -> None:
        db.add(CustomsAuditEntry(
            shipment_id=shipment_id, document_id=document_id, rule_id=rule_id,
            actor_id=actor.id if actor else None, actor_email=actor.email if actor else None,
            actor_role=actor.role if actor else "SYSTEM", action=action,
            previous_value_json=previous, new_value_json=new, notes=notes,
        ))

    @classmethod
    def ensure_catalog_and_rules(cls, db: Session) -> None:
        if db.query(HsCodeCatalog.id).first() is None:
            csv_path = Path(BASE_DIR) / "app" / "datasets" / "hs_codes.csv"
            if csv_path.exists():
                with csv_path.open(newline="", encoding="utf-8-sig") as source:
                    for row in csv.DictReader(source):
                        db.add(HsCodeCatalog(
                            hs_code=row["hs_code"].strip(), chapter=row["chapter"].strip(),
                            heading=row["heading"].strip(), description=row["description"].strip(),
                            category=row["category"].strip(),
                            keywords_json=[x.strip().lower() for x in row.get("keywords", "").split(",") if x.strip()],
                            restricted_flag=row.get("restricted_flag", "false").lower() == "true",
                            restriction_note=row.get("restriction_note") or None,
                            source_name=row.get("source_name") or "Maintained FreightQuote reference catalog",
                        ))
        if db.query(CustomsRule.id).filter(CustomsRule.rule_code == cls.DEFAULT_RULE["rule_code"]).first() is None:
            db.add(CustomsRule(**cls.DEFAULT_RULE, version_number=1, is_active=True))
        db.commit()

    @staticmethod
    def get_shipment(db: Session, shipment_id: str, user: User) -> ShipmentRequest:
        shipment = db.get(ShipmentRequest, shipment_id)
        if not shipment or (user.role != UserRole.ADMIN.value and shipment.customer_id != user.id):
            raise HTTPException(status_code=404, detail="Shipment not found.")
        return shipment

    @classmethod
    def assess(cls, db: Session, shipment: ShipmentRequest, actor: User | None = None) -> CustomsShipmentAssessment:
        cls.ensure_catalog_and_rules(db)
        now = datetime.now(timezone.utc)
        country = (shipment.destination_country or "").strip().casefold()
        cargo_type = (shipment.cargo_type or "").strip().casefold()
        rules = db.query(CustomsRule).filter(CustomsRule.is_active.is_(True)).all()
        applicable = []
        for rule in rules:
            start = rule.effective_from
            end = rule.effective_to
            if start and start.tzinfo is None:
                start = start.replace(tzinfo=timezone.utc)
            if end and end.tzinfo is None:
                end = end.replace(tzinfo=timezone.utc)
            if start and start > now or end and end < now:
                continue
            if rule.destination_country and rule.destination_country.casefold() != country:
                continue
            if rule.cargo_type and rule.cargo_type.casefold() != cargo_type:
                continue
            applicable.append(rule)

        documents = (db.query(ShipmentDocument)
                     .filter(ShipmentDocument.shipment_id == shipment.id, ShipmentDocument.is_latest.is_(True))
                     .order_by(ShipmentDocument.created_at.asc()).all())
        submitted = [d for d in documents if d.is_submitted]
        present_types = {d.document_type for d in submitted}
        required_docs = sorted({kind for rule in applicable for kind in (rule.mandatory_documents_json or [])})
        missing_docs = [kind for kind in required_docs if kind not in present_types]
        shipment_values = cls._shipment_required_values(shipment)
        required_fields = sorted({"destination_country", "cargo_description", "country_of_origin", "declared_hs_code"} |
                                 {field for rule in applicable for field in (rule.mandatory_fields_json or [])})
        missing_fields = cls._missing_required_fields(shipment_values, required_fields)
        discrepancies: list[dict[str, Any]] = []
        by_type: dict[str, list[ShipmentDocument]] = {}
        for doc in submitted:
            by_type.setdefault(doc.document_type, []).append(doc)
        invoice = next(iter(by_type.get("Commercial Invoice", [])), None)
        packing = next(iter(by_type.get("Packing List", [])), None)
        if invoice and packing:
            inv_weight = cls._number((invoice.extracted_fields or {}).get("weight_kg"))
            pack_weight = cls._number((packing.extracted_fields or {}).get("weight_kg"))
            if inv_weight is not None and pack_weight is not None and abs(inv_weight - pack_weight) > max(25, max(inv_weight, pack_weight) * 0.02):
                discrepancies.append(cls._discrepancy(invoice, packing, "weight_kg", inv_weight, pack_weight,
                    "Invoice and packing list weights differ by more than 2% or 25 kg.", "Confirm gross versus net weight and submit corrected documents."))
            inv_qty = cls._number((invoice.extracted_fields or {}).get("quantity"))
            pack_qty = cls._number((packing.extracted_fields or {}).get("quantity"))
            if inv_qty is not None and pack_qty is not None and inv_qty != pack_qty:
                discrepancies.append(cls._discrepancy(invoice, packing, "quantity", inv_qty, pack_qty,
                    "Invoice and packing list quantities differ.", "Reconcile package and unit quantities across both documents."))
        for doc in submitted:
            extracted = doc.extracted_fields or {}
            checks = {
                "goods_description": (shipment.cargo_description, "cargo_description"),
                "country_of_origin": (shipment.country_of_origin, "country_of_origin"),
            }
            updated_results = dict(doc.extraction_results or {})
            for extracted_name, (shipment_value, shipment_field) in checks.items():
                value = extracted.get(extracted_name)
                if not value or not shipment_value:
                    continue
                comparable_doc = re.sub(r"\s+", " ", str(value)).strip().casefold()
                comparable_shipment = re.sub(r"\s+", " ", str(shipment_value)).strip().casefold()
                matches = comparable_doc == comparable_shipment or comparable_doc in comparable_shipment or comparable_shipment in comparable_doc
                status = "MATCHED" if matches else "VALIDATION_FAILED"
                updated_results[extracted_name] = {**updated_results.get(extracted_name, {}),
                    "validation_result": {"status": status,
                        "message": "Compared with saved shipment information; administrator review is still required."}}
                if not matches:
                    discrepancies.append({"field": shipment_field, "source_documents": [doc.id],
                        "values": {"shipment": shipment_value, doc.document_type: value}, "severity": "HIGH",
                        "explanation": f"Extracted {shipment_field.replace('_', ' ')} differs from the saved shipment information.",
                        "recommended_correction": "Confirm the shipment value or upload a corrected document."})
            weight_value = cls._number(extracted.get("weight_kg") or extracted.get("gross_weight_kg"))
            if weight_value is not None and shipment.cargo_weight:
                tolerance = max(25, max(weight_value, float(shipment.cargo_weight)) * 0.02)
                matched = abs(weight_value - float(shipment.cargo_weight)) <= tolerance
                field_name = "weight_kg" if "weight_kg" in extracted else "gross_weight_kg"
                updated_results[field_name] = {**updated_results.get(field_name, {}),
                    "validation_result": {"status": "MATCHED" if matched else "VALIDATION_FAILED",
                        "message": "Compared with saved shipment weight using a 2% or 25 kg tolerance; administrator review is still required."}}
                if not matched:
                    discrepancies.append({"field": "cargo_weight", "source_documents": [doc.id],
                        "values": {"shipment_kg": shipment.cargo_weight, doc.document_type: weight_value}, "severity": "HIGH",
                        "explanation": "Extracted document weight differs from saved shipment weight by more than 2% or 25 kg.",
                        "recommended_correction": "Confirm gross versus net cargo weight and update the shipment or document."})
            if updated_results != (doc.extraction_results or {}):
                doc.extraction_results = updated_results
        hs_result = cls.verify_hs(db, shipment.declared_hs_code, shipment.cargo_description or shipment.cargo_type)
        restricted_reasons = []
        cargo_text = f"{shipment.cargo_type} {shipment.cargo_description or ''}".casefold()
        for code in db.query(HsCodeCatalog).filter(HsCodeCatalog.is_active.is_(True), HsCodeCatalog.restricted_flag.is_(True)).all():
            terms = code.keywords_json or []
            if any(term and term.casefold() in cargo_text for term in terms):
                restricted_reasons.append(f"Cargo description matches restricted screening entry {code.hs_code}; {code.restriction_note or 'admin review required'}")
        risk_reasons = []
        risk_reasons.extend(f"Missing mandatory document: {name}" for name in missing_docs)
        risk_reasons.extend(f"Required shipment field missing: {name}" for name in missing_fields)
        risk_reasons.extend(d["explanation"] for d in discrepancies)
        risk_reasons.extend(restricted_reasons)
        if hs_result["status"] in {"NEEDS_MANUAL_REVIEW", "NOT_FOUND_IN_REFERENCE", "FORMAT_INVALID", "INVALID_FORMAT", "UNABLE_TO_VERIFY"}:
            risk_reasons.append(f"HS Code screening: {hs_result['status']}")
        existing = db.query(CustomsShipmentAssessment).filter_by(shipment_id=shipment.id).first()
        hs_status = existing.hs_admin_override_status if existing and existing.hs_admin_override_status else hs_result["status"]
        risk = "HIGH" if restricted_reasons or discrepancies else "MEDIUM" if missing_docs or missing_fields or hs_status not in {"POTENTIAL_MATCH", "VERIFIED", "ADMIN_VERIFIED"} else "LOW"
        approved = [d for d in submitted if d.review_status == "APPROVED"]
        verification = cls._verification_status(submitted, missing_docs, missing_fields, discrepancies, hs_status)

        assessment = existing
        old_readiness = assessment.clearance_readiness if assessment else "NOT_READY"
        if assessment is None:
            assessment = CustomsShipmentAssessment(shipment_id=shipment.id, customer_id=shipment.customer_id)
            db.add(assessment)
        assessment.workflow_stage = cls._stage(shipment, documents, submitted, assessment.admin_decision, missing_fields)
        assessment.verification_status = verification
        assessment.risk_level = risk
        assessment.clearance_readiness = "READY_FOR_CLEARANCE" if assessment.admin_decision == "APPROVED" and verification == "Passed" and risk == "LOW" else ("UNDER_ADMIN_REVIEW" if assessment.admin_decision == "PENDING" and submitted else "NOT_READY")
        assessment.hs_verification_status = hs_status
        assessment.hs_evidence_json = hs_result
        assessment.applied_rules_json = [{"rule_code": r.rule_code, "version": r.version_number, "title": r.title,
            "mandatory_documents": r.mandatory_documents_json or []} for r in applicable]
        assessment.missing_documents_json = missing_docs
        assessment.missing_fields_json = sorted(set(missing_fields))
        assessment.discrepancies_json = discrepancies
        assessment.risk_reasons_json = risk_reasons
        assessment.updated_at = now
        if risk in {"HIGH", "MEDIUM"} and assessment.workflow_stage != "LEGACY_INCOMPLETE":
            NotificationService.create_notification(
                db, shipment.customer_id, "CUSTOMS", "HIGH" if risk == "HIGH" else "WARNING",
                "Customs review needs attention", "; ".join(risk_reasons[:4]) or "Customs information needs review.",
                shipment.id, f"customs:{shipment.id}:{risk}:{len(missing_docs)}:{len(discrepancies)}",
            )
        if old_readiness != assessment.clearance_readiness:
            cls._audit(db, "CLEARANCE_READINESS_UPDATED", actor, shipment.id,
                       previous={"readiness": old_readiness}, new={"readiness": assessment.clearance_readiness})
        db.commit()
        db.refresh(assessment)
        return assessment

    @staticmethod
    def _shipment_required_values(shipment: ShipmentRequest) -> dict[str, Any]:
        return {
            "destination_country": shipment.destination_country,
            "cargo_description": shipment.cargo_description,
            "country_of_origin": shipment.country_of_origin,
            "declared_hs_code": shipment.declared_hs_code,
            "cargo_weight": shipment.cargo_weight,
            "container_quantity": shipment.container_quantity,
        }

    @staticmethod
    def _missing_required_fields(values: dict[str, Any], required_fields: list[str]) -> list[str]:
        return [field for field in required_fields if values.get(field) in (None, "", 0)]

    @staticmethod
    def _verification_status(submitted: list[ShipmentDocument], missing_documents: list[str],
                             missing_fields: list[str], discrepancies: list[dict[str, Any]],
                             hs_status: str) -> str:
        if any(document.review_status == "REJECTED" for document in submitted):
            return "Failed"
        if missing_documents or missing_fields:
            return "Incomplete"
        if any(document.review_status == "NEEDS_CORRECTION" for document in submitted) or discrepancies:
            return "Needs Review"
        if not submitted:
            return "Pending"
        if all(document.review_status == "APPROVED" for document in submitted) and hs_status in {"VERIFIED", "ADMIN_VERIFIED"}:
            return "Passed"
        return "Needs Review"

    @staticmethod
    def _stage(shipment: ShipmentRequest, documents: list[ShipmentDocument], submitted: list[ShipmentDocument],
               decision: str, missing_fields: list[str]) -> str:
        if decision == "CORRECTION_REQUIRED":
            return "CORRECTION_REQUIRED"
        if decision == "ESCALATED":
            return "ESCALATED"
        if decision == "APPROVED":
            return "INTERNAL_READINESS_APPROVED"
        if submitted:
            return "UNDER_REVIEW"
        if documents:
            return "DRAFT"
        created = shipment.created_at
        if created and created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        legacy_cutoff = datetime(2026, 12, 28, tzinfo=timezone.utc)
        if missing_fields and created and created < legacy_cutoff:
            return "LEGACY_INCOMPLETE"
        return "NOT_SUBMITTED"

    @staticmethod
    def _number(value: Any) -> float | None:
        if value is None:
            return None
        try:
            return float(str(value).replace(",", "").replace("$", "").strip())
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _discrepancy(a: ShipmentDocument, b: ShipmentDocument, field: str, va: Any, vb: Any,
                     explanation: str, recommendation: str) -> dict[str, Any]:
        return {"field": field, "source_documents": [a.id, b.id], "values": {a.document_type: va, b.document_type: vb},
                "severity": "HIGH", "explanation": explanation, "recommended_correction": recommendation}

    @staticmethod
    def verify_hs(db: Session, hs_code: str | None, cargo_description: str | None) -> dict[str, Any]:
        if not hs_code:
            return {"status": "UNABLE_TO_VERIFY", "provided_code": None, "source": None, "evidence": "No customer-provided HS Code."}
        code = re.sub(r"\D", "", hs_code)
        if not hs_code.strip().isdigit() or len(code) not in {4, 6, 8, 10, 12}:
            return {"status": "FORMAT_INVALID", "provided_code": hs_code, "source": "HS format validation", "evidence": "HS codes must contain 4, 6, 8, 10, or 12 digits."}
        item = db.query(HsCodeCatalog).filter(HsCodeCatalog.hs_code == code, HsCodeCatalog.is_active.is_(True)).first()
        if not item:
            return {"status": "NOT_FOUND_IN_REFERENCE", "provided_code": hs_code, "source": "Maintained FreightQuote reference catalog", "evidence": "The format is valid, but this code is not present in the configured reference catalog. This does not establish that the code is invalid."}
        description = (cargo_description or "").casefold()
        terms = [item.category.casefold(), *[x.casefold() for x in item.keywords_json or []]]
        matches = [term for term in terms if term and term in description]
        return {"status": "UNABLE_TO_VERIFY", "provided_code": item.hs_code,
                "catalog_description": item.description, "category": item.category, "matched_terms": matches,
                "restricted_flag": item.restricted_flag, "restriction_note": item.restriction_note,
                "source": item.source_name,
                "evidence": ("Catalog text comparison found a possible description match; authorized human classification review is required."
                    if matches else "Catalog entry found, but cargo wording did not verify the classification. Authorized human review is required.")}

    @classmethod
    def update_document_review(cls, db: Session, document: ShipmentDocument, admin: User,
                               decision: str, comments: str | None = None,
                               fields: dict[str, Any] | None = None,
                               internal_review_notes: str | None = None) -> ShipmentDocument:
        if decision not in {"APPROVED", "REJECTED", "NEEDS_CORRECTION", "ESCALATED"}:
            raise HTTPException(status_code=422, detail="Unsupported document decision.")
        previous = {"review_status": document.review_status, "verified_fields": document.verified_fields,
                    "extraction_results": document.extraction_results or {}}
        if fields is not None:
            document.verified_fields = fields
        results = dict(document.extraction_results or {})
        for field, result in results.items():
            if not isinstance(result, dict):
                continue
            result["review_status"] = decision
            result["validation_result"] = {"status": decision, "message": comments or "Reviewed by authorized administrator."}
            if fields is not None and field in fields:
                result["verified_value"] = fields[field]
        document.extraction_results = results
        document.review_status = decision
        document.admin_comments = comments if decision in {"NEEDS_CORRECTION", "REJECTED"} else None
        document.reviewed_by = admin.id
        document.reviewed_at = datetime.now(timezone.utc)
        cls._audit(db, f"DOCUMENT_{decision}", admin, document.shipment_id, document.id, previous=previous,
                   new={"review_status": decision, "verified_fields": document.verified_fields,
                        "extraction_results": document.extraction_results,
                        "internal_review_notes": internal_review_notes.strip() if internal_review_notes and internal_review_notes.strip() else None},
                   notes=comments if decision in {"NEEDS_CORRECTION", "REJECTED"} else None)
        db.commit()
        db.refresh(document)
        if document.shipment_id:
            shipment = db.get(ShipmentRequest, document.shipment_id)
            if shipment:
                cls.assess(db, shipment, admin)
                NotificationService.create_notification(db, document.customer_id, "CUSTOMS",
                    "WARNING" if decision != "APPROVED" else "INFO", "Document review updated",
                    f"{document.document_type}: {decision.replace('_', ' ').lower()}. "
                    f"{(comments or '') if decision in {'NEEDS_CORRECTION', 'REJECTED'} else ''}".strip(),
                    shipment.id, f"customs-document:{document.id}:{decision}:{document.reviewed_at.isoformat()}", False)
        return document

    @classmethod
    def save_rule(cls, db: Session, data: dict[str, Any], admin: User, rule: CustomsRule | None = None) -> CustomsRule:
        if not data.get("rule_code") or not data.get("title"):
            raise HTTPException(status_code=422, detail="Rule code and title are required.")
        previous = None
        if rule:
            previous = cls.rule_snapshot(rule)
            for key, value in data.items():
                if key not in {"id", "created_at", "updated_at"} and hasattr(rule, key):
                    setattr(rule, key, value)
            rule.version_number += 1
            rule.updated_by = admin.id
        else:
            rule = CustomsRule(**data, created_by=admin.id, updated_by=admin.id, version_number=1)
            db.add(rule)
            db.flush()
        snapshot = cls.rule_snapshot(rule)
        db.add(CustomsRuleVersion(rule_id=rule.id, version_number=rule.version_number, snapshot_json=snapshot,
                                  changed_by=admin.id, changed_by_email=admin.email))
        cls._audit(db, "RULE_CREATED" if previous is None else "RULE_UPDATED", admin, rule_id=rule.id, previous=previous, new=snapshot)
        db.commit()
        db.refresh(rule)
        return rule

    @staticmethod
    def rule_snapshot(rule: CustomsRule) -> dict[str, Any]:
        return {k: getattr(rule, k) for k in ("rule_code", "title", "description", "destination_country", "cargo_type",
            "mandatory_documents_json", "mandatory_fields_json", "restricted_keywords_json", "effective_from", "effective_to", "version_number", "is_active")}

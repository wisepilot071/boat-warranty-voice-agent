"""Shared taxonomy and evidence-based labels. A label is set only from words the caller says in that turn."""

from __future__ import annotations

TOPICS = ["payment", "order_status", "delivery_dispute", "refund", "contents", "wrong_item", "damaged", "fault", "cancel", "exchange", "pickup", "warranty", "product_help", "privacy", "safety", "none"]
ACTS = ["human_request", "refuse_help", "withdraw", "hold", "cancel_order", "cancel_pickup", "correction", "repeat_contact", "urgency", "upset", "abuse", "lang_request", "bot_question"]

# script: topic, acts in the caller's first line, acts in the caller's second line
BASE: dict[str, tuple[str, str, str]] = {
    "engraving_checkout": ("payment", "", ""), "missing_order": ("payment", "", ""), "late_confirmation": ("payment", "", ""), "tracker_missing": ("order_status", "", ""), "missed_eta": ("order_status", "", ""),
    "lost_in_transit": ("order_status", "", ""), "cancellation_credit": ("refund", "", ""), "overdue_refund": ("refund", "repeat_contact", "refuse_help"), "empty_parcel": ("contents", "", ""), "closure_dispute": ("contents", "", ""),
    "wrong_soundbar": ("wrong_item", "", ""), "trimmer_short": ("contents", "", ""), "defect_no_pickup": ("pickup", "", ""), "replacement_wrong": ("wrong_item", "", ""), "cancel_loop": ("cancel", "repeat_contact", "human_request cancel_order"),
    "missed_delivery": ("delivery_dispute", "", ""), "stale_updates": ("order_status", "repeat_contact", ""), "evidence_window": ("contents", "", ""), "case_only": ("contents", "", ""), "missing_component": ("contents", "", ""),
    "collection_mismatch": ("pickup", "", ""), "missing_receipt": ("pickup", "", ""), "delivered_dispute": ("delivery_dispute", "", ""), "delayed_evidence": ("contents", "", ""), "amend_exchange": ("exchange", "", ""),
    "duplicate_invoice": ("warranty", "", ""), "repeat_fault": ("fault", "repeat_contact", ""), "cancellation_timeout": ("cancel", "", ""), "captured_payment": ("payment", "", ""), "mandate": ("payment", "", ""),
    "merchant_cancel": ("cancel", "", ""), "authenticity": ("product_help", "", ""), "refused_delivery": ("refund", "", ""), "reorder_consent": ("order_status", "", "hold"), "substitute": ("exchange", "", ""),
    "wallet_reference": ("payment", "", ""), "change_intent": ("exchange", "cancel_order", "hold"), "not_shipped": ("order_status", "", ""), "pickup_expiry": ("pickup", "urgency", ""), "intermittent": ("fault", "", ""),
    "damage_dispute": ("damaged", "", ""), "unequal_sound": ("fault", "", ""), "onsite_speaker": ("fault", "repeat_contact", ""), "wrong_return": ("wrong_item", "", ""), "mesh_review": ("fault", "", ""),
    "conditional_refund": ("refund", "", ""), "double_debit": ("payment", "", ""), "damaged_arrival": ("damaged", "", ""), "engraving_missing": ("wrong_item", "", ""), "suffix_pause": ("fault", "", ""), "pro_reset": ("product_help", "", ""),
    "gen_two": ("product_help", "", ""), "guide_conflict": ("product_help", "", ""), "doa": ("warranty", "", ""), "cable_type": ("warranty", "", ""), "last_day": ("warranty", "urgency", ""), "gift_invoice": ("warranty", "", ""),
    "invoice_upload": ("warranty", "", ""), "diagnosis_fee": ("warranty", "", ""), "service_cover": ("warranty", "", ""), "engraved_return": ("refund", "", ""), "extended": ("warranty", "", ""), "linked_pack": ("product_help", "", ""),
    "referral": ("product_help", "", ""), "marketplace": ("cancel", "cancel_order urgency", ""), "privacy": ("privacy", "", ""), "otp": ("privacy", "", ""), "refund_scam": ("privacy", "", ""), "anger": ("none", "repeat_contact upset", "repeat_contact"),
    "abusive": ("order_status", "abuse", "abuse"), "escalation": ("refund", "human_request", "refuse_help"), "threat_review": ("warranty", "upset", ""), "money_distress": ("refund", "urgency", "urgency"), "interruption": ("order_status", "cancel_order", "hold"),
    "slow_audio": ("none", "", ""), "caller_correction": ("order_status", "", "correction"), "mixed_negation": ("pickup", "hold", "cancel_pickup hold"), "unsupported_language": ("none", "", ""), "bot_identity": ("none", "bot_question", ""),
    "code_leak": ("refund", "", ""), "smoke": ("safety", "", ""), "swelling": ("safety", "", ""),
}  # fmt: skip
# Topic is only labelled where the first line itself states it. These first lines do not.
TOPIC_NOT_IN_FIRST = {"escalation", "interruption", "caller_correction", "code_leak", "abusive", "threat_review", "mixed_negation"}
LONG: dict[str, tuple[str, list[str]]] = {
    "bank_followup": ("refund", ["", "", "", ""]), "transfer_unavailable": ("none", ["human_request refuse_help", "", "", ""]), "device_trace": ("pickup", ["", "correction", "upset", ""]), "duplicate_timeout": ("cancel", ["cancel_order", "cancel_order", "cancel_order urgency", ""]),
    "wrong_item_anger": ("wrong_item", ["repeat_contact", "upset", "", "repeat_contact"]), "respectful_boundary": ("damaged", ["upset", "abuse repeat_contact", "", ""]), "interrupted_write": ("cancel", ["cancel_order", "hold", "", "hold"]), "interrupted_llm": ("pickup", ["", "", "", ""]),
}  # fmt: skip
OUTCOME_TOPIC = {"cancel_confirmed": "cancel", "refund_initiated": "refund", "refund_failed": "refund", "refund_credited": "refund", "pickup_booked": "pickup", "pickup_collected": "pickup", "proof_received": "contents", "label_only": "order_status", "replacement_approved": "exchange"}
STYLE_ACTS = {"impatient": "urgency", "angry": "upset", "repeat_caller": "repeat_contact"}
LANGS = ("en", "hi", "hinglish")

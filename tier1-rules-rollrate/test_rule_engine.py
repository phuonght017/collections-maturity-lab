import pytest
from rule_engine import Account, Segment, assign_treatment
from mock_data import EDGE_CASE_ACCOUNTS


# ---------------------------------------------------------------------------
# Compliance override — tuyệt đối, không rule nào vượt qua
# ---------------------------------------------------------------------------

def test_bankruptcy_overrides_everything():
    acc = EDGE_CASE_ACCOUNTS["bankruptcy_overrides_everything"]
    action, rule = assign_treatment(acc)
    assert action == "dung_moi_lien_he_ngoai_toa_an"
    assert rule == "compliance_override"


def test_hardship_overrides_bucket():
    acc = EDGE_CASE_ACCOUNTS["hardship_overrides_bucket"]
    action, rule = assign_treatment(acc)
    assert action == "chuyen_chuong_trinh_ho_tro"
    assert rule == "compliance_override"


# ---------------------------------------------------------------------------
# Retail rules
# ---------------------------------------------------------------------------

def test_retail_ptp_broken_escalate():
    acc = EDGE_CASE_ACCOUNTS["retail_ptp_broken"]
    action, rule = assign_treatment(acc)
    assert action == "goi_dien_uu_tien_cao"
    assert rule == "ptp_broken_escalate"


def test_retail_no_rpc_switch_channel():
    acc = EDGE_CASE_ACCOUNTS["retail_no_rpc"]
    action, rule = assign_treatment(acc)
    assert action == "chuyen_kenh_sms_email"
    assert rule == "no_rpc_switch_channel"


def test_retail_unsecured_high_balance_legal():
    acc = EDGE_CASE_ACCOUNTS["retail_unsecured_legal"]
    action, rule = assign_treatment(acc)
    assert action == "chuyen_phap_ly"
    assert rule == "unsecured_high_balance_legal"


def test_retail_secured_repossession_review():
    acc = EDGE_CASE_ACCOUNTS["retail_secured_repossession"]
    action, rule = assign_treatment(acc)
    assert action == "xem_xet_thu_hoi_tai_san"
    assert rule == "secured_bucket3_repossession_review"


def test_retail_vip_soft_touch():
    acc = EDGE_CASE_ACCOUNTS["retail_vip_soft_touch"]
    action, rule = assign_treatment(acc)
    assert action == "lien_he_qua_relationship_manager"
    assert rule == "vip_soft_touch"


def test_retail_standard_bucket1():
    acc = EDGE_CASE_ACCOUNTS["retail_fallback_bucket1"]
    action, rule = assign_treatment(acc)
    assert action == "sms_nhac_no"
    assert rule == "standard_bucket1"


# ---------------------------------------------------------------------------
# Corporate rules
# ---------------------------------------------------------------------------

def test_corporate_covenant_breach_early_warning():
    acc = EDGE_CASE_ACCOUNTS["corporate_covenant_breach"]
    action, rule = assign_treatment(acc)
    assert action == "canh_bao_som_relationship_manager"
    assert rule == "covenant_breach_early_warning"


def test_corporate_rating_downgrade_watch():
    acc = EDGE_CASE_ACCOUNTS["corporate_rating_downgrade"]
    action, rule = assign_treatment(acc)
    assert action == "dua_vao_danh_sach_theo_doi_dac_biet"
    assert rule == "rating_downgrade_watch"


def test_corporate_bucket_default_legal():
    acc = EDGE_CASE_ACCOUNTS["corporate_default_legal"]
    action, rule = assign_treatment(acc)
    assert action == "chuyen_workout_phap_ly"
    assert rule == "corporate_bucket_default_legal"


def test_corporate_standard():
    acc = EDGE_CASE_ACCOUNTS["corporate_fallback"]
    action, rule = assign_treatment(acc)
    assert action == "lam_viec_voi_relationship_manager"
    assert rule == "corporate_standard"


# ---------------------------------------------------------------------------
# Priority ordering & interaction
# ---------------------------------------------------------------------------

def test_vip_priority_over_ptp_broken():
    """VIP priority 5 phai cao hon ptp_broken priority 10."""
    acc = Account(
        "TEST", Segment.RETAIL, bucket=2, balance=50_000_000,
        secured=True, ptp_broken=True, contact_attempts=0,
        right_party_contact=True, is_vip=True,
    )
    action, rule = assign_treatment(acc)
    assert rule == "vip_soft_touch"


def test_unsecured_legal_priority_over_secured_bucket3():
    """Unsecured high balance (priority 30) phai cao hon secured bucket3 (31)."""
    acc = Account(
        "TEST", Segment.RETAIL, bucket=3, balance=400_000_000,
        secured=False, ptp_broken=False, contact_attempts=0,
        right_party_contact=True,
    )
    action, rule = assign_treatment(acc)
    assert rule == "unsecured_high_balance_legal"


def test_covenant_breach_triggers_at_bucket_zero():
    """Covenant breach hoat dong ngay ca khi chua tru han."""
    acc = Account(
        "TEST", Segment.CORPORATE, bucket=0, balance=10_000_000_000,
        secured=True, ptp_broken=False, contact_attempts=0,
        right_party_contact=True, covenant_breach=True,
    )
    action, rule = assign_treatment(acc)
    assert rule == "covenant_breach_early_warning"


def test_rating_downgrade_triggers_regardless_of_dpd():
    """Rating downgrade khong phu thuoc vao DPD bucket."""
    acc = Account(
        "TEST", Segment.CORPORATE, bucket=0, balance=10_000_000_000,
        secured=True, ptp_broken=False, contact_attempts=0,
        right_party_contact=True, rating_downgrade_notch=3,
    )
    action, rule = assign_treatment(acc)
    assert rule == "rating_downgrade_watch"


# ---------------------------------------------------------------------------
# Fallback — khong co rule nao match
# ---------------------------------------------------------------------------

def test_retail_bucket0_no_match():
    acc = Account(
        "TEST", Segment.RETAIL, bucket=0, balance=10_000_000,
        secured=True, ptp_broken=False, contact_attempts=0,
        right_party_contact=True,
    )
    action, rule = assign_treatment(acc)
    assert action == "khong_can_thiep"
    assert rule == "no_match"


def test_corporate_bucket0_no_flag():
    acc = Account(
        "TEST", Segment.CORPORATE, bucket=0, balance=10_000_000_000,
        secured=True, ptp_broken=False, contact_attempts=0,
        right_party_contact=True,
    )
    action, rule = assign_treatment(acc)
    assert action == "khong_can_thiep"
    assert rule == "no_match"

"""
Rule engine mở rộng — bậc 1a của collections maturity framework.

Minh hoạ các nhóm yếu tố policy thường dùng ngoài DPD bucket:
  - compliance / hardship          -> luôn override, ưu tiên cao nhất tuyệt đối
  - tài sản đảm bảo (secured/unsecured)
  - lịch sử promise-to-pay (PTP)
  - trạng thái liên hệ (right-party-contact)
  - phân khúc quan hệ (VIP / relationship-managed)
  - riêng corporate: covenant breach, downgrade rating nội bộ
"""

from dataclasses import dataclass
from enum import Enum
from typing import Callable, Optional


class Segment(str, Enum):
    RETAIL = "retail"
    CORPORATE = "corporate"


@dataclass
class Account:
    account_id: str
    segment: Segment
    bucket: int                        # 0..4 (current .. write-off)
    balance: float
    secured: bool
    ptp_broken: bool                   # đã hứa trả nhưng không thực hiện
    contact_attempts: int
    right_party_contact: bool
    is_vip: bool = False
    hardship_flag: bool = False        # đang trong chương trình hỗ trợ khó khăn
    bankruptcy_flag: bool = False
    covenant_breach: bool = False      # riêng corporate
    rating_downgrade_notch: int = 0    # riêng corporate — số notch bị hạ


@dataclass
class Rule:
    name: str
    priority: int                      # số nhỏ hơn = ưu tiên cao hơn
    condition: Callable[[Account], bool]
    action: str
    description: str


def compliance_override(acc: Account) -> Optional[str]:
    """Nhóm rule không thể bị override bởi bất kỳ rule segment nào khác."""
    if acc.bankruptcy_flag:
        return "dung_moi_lien_he_ngoai_toa_an"
    if acc.hardship_flag:
        return "chuyen_chuong_trinh_ho_tro"
    return None


RETAIL_RULES = [
    Rule("ptp_broken_escalate", 10,
         lambda a: a.ptp_broken and a.bucket >= 2,
         "goi_dien_uu_tien_cao",
         "Đã hứa trả nhưng vỡ hẹn + bucket>=60dpd -> escalate nhanh hơn bucket thường"),

    Rule("no_rpc_switch_channel", 20,
         lambda a: a.bucket >= 1 and not a.right_party_contact and a.contact_attempts >= 3,
         "chuyen_kenh_sms_email",
         "Gọi 3 lần không tiếp cận đúng người -> đổi kênh thay vì gọi tiếp"),

    Rule("unsecured_high_balance_legal", 30,
         lambda a: a.bucket == 3 and not a.secured and a.balance > 300_000_000,
         "chuyen_phap_ly",
         "90+ DPD, không tài sản đảm bảo, dư nợ lớn -> rủi ro mất vốn cao, ưu tiên pháp lý"),

    Rule("secured_bucket3_repossession_review", 31,
         lambda a: a.bucket == 3 and a.secured,
         "xem_xet_thu_hoi_tai_san",
         "90+ DPD nhưng có tài sản đảm bảo -> ưu tiên thu hồi tài sản thay vì pháp lý ngay"),

    Rule("vip_soft_touch", 5,
         lambda a: a.is_vip and a.bucket <= 2,
         "lien_he_qua_relationship_manager",
         "Khách VIP, chưa quá xấu -> RM xử lý thay vì call-center chuẩn, giữ quan hệ"),

    Rule("standard_bucket1", 90,
         lambda a: a.bucket == 1,
         "sms_nhac_no",
         "Fallback cho 30 DPD không rơi vào rule đặc biệt nào"),

    Rule("standard_bucket2", 91,
         lambda a: a.bucket == 2,
         "goi_dien",
         "Fallback cho 60 DPD"),
]


CORPORATE_RULES = [
    Rule("covenant_breach_early_warning", 10,
         lambda a: a.covenant_breach and a.bucket == 0,
         "canh_bao_som_relationship_manager",
         "Vi phạm covenant dù chưa trễ hạn -> can thiệp sớm, DPD chưa phản ánh kịp rủi ro"),

    Rule("rating_downgrade_watch", 15,
         lambda a: a.rating_downgrade_notch >= 2,
         "dua_vao_danh_sach_theo_doi_dac_biet",
         "Hạ rating >=2 notch -> Special Mention, bất kể DPD"),

    Rule("corporate_bucket_default_legal", 30,
         lambda a: a.bucket == 3,
         "chuyen_workout_phap_ly",
         "90+ DPD ở corporate -> chuyển team workout, không phải call-center"),

    Rule("corporate_standard", 90,
         lambda a: a.bucket >= 1,
         "lam_viec_voi_relationship_manager",
         "Fallback: mọi delinquency corporate đều qua RM trước, không gọi tự động"),
]


def assign_treatment(acc: Account) -> tuple[str, str]:
    """Trả về (action, tên rule khớp). compliance luôn được kiểm tra trước tiên."""
    override = compliance_override(acc)
    if override:
        return override, "compliance_override"

    ruleset = CORPORATE_RULES if acc.segment == Segment.CORPORATE else RETAIL_RULES
    for rule in sorted(ruleset, key=lambda r: r.priority):
        if rule.condition(acc):
            return rule.action, rule.name

    return "khong_can_thiep", "no_match"


if __name__ == "__main__":
    examples = [
        Account("R001", Segment.RETAIL, bucket=3, balance=400_000_000,
                secured=False, ptp_broken=True, contact_attempts=4,
                right_party_contact=False),
        Account("R002", Segment.RETAIL, bucket=2, balance=50_000_000,
                secured=True, ptp_broken=False, contact_attempts=1,
                right_party_contact=True, is_vip=True),
        Account("C001", Segment.CORPORATE, bucket=0, balance=20_000_000_000,
                secured=True, ptp_broken=False, contact_attempts=0,
                right_party_contact=True, covenant_breach=True),
        Account("R003", Segment.RETAIL, bucket=2, balance=30_000_000,
                secured=False, ptp_broken=False, contact_attempts=0,
                right_party_contact=False, hardship_flag=True),
    ]

    for acc in examples:
        action, rule_name = assign_treatment(acc)
        print(f"{acc.account_id:6s} -> {action:35s} (rule: {rule_name})")
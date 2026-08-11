"""
Mock data cho rule_engine_extended.py.

Hai loại dữ liệu:
  1. EDGE_CASE_ACCOUNTS — một bộ account nhỏ, mỗi account thiết kế để chạm
     đúng một rule cụ thể. Dùng cho unit test (test_rule_engine.py).
  2. generate_portfolio() — sinh ngẫu nhiên một danh mục lớn hơn (có seed
     để tái lập), dùng để test ở quy mô / xuất CSV giống dữ liệu thật.
"""

import csv
import random
from pathlib import Path

from rule_engine import Account, Segment


# ---------------------------------------------------------------------------
# 1) Edge-case accounts — mỗi account nhắm trúng một rule để test rõ ràng
# ---------------------------------------------------------------------------

EDGE_CASE_ACCOUNTS = {
    "bankruptcy_overrides_everything": Account(
        "E01", Segment.RETAIL, bucket=3, balance=999_000_000,
        secured=False, ptp_broken=True, contact_attempts=5,
        right_party_contact=False, bankruptcy_flag=True,
    ),
    "hardship_overrides_bucket": Account(
        "E02", Segment.RETAIL, bucket=2, balance=30_000_000,
        secured=False, ptp_broken=False, contact_attempts=0,
        right_party_contact=False, hardship_flag=True,
    ),
    "retail_ptp_broken": Account(
        "E03", Segment.RETAIL, bucket=2, balance=40_000_000,
        secured=True, ptp_broken=True, contact_attempts=1,
        right_party_contact=True,
    ),
    "retail_no_rpc": Account(
        "E04", Segment.RETAIL, bucket=1, balance=20_000_000,
        secured=False, ptp_broken=False, contact_attempts=3,
        right_party_contact=False,
    ),
    "retail_unsecured_legal": Account(
        "E05", Segment.RETAIL, bucket=3, balance=350_000_000,
        secured=False, ptp_broken=False, contact_attempts=2,
        right_party_contact=True,
    ),
    "retail_secured_repossession": Account(
        "E06", Segment.RETAIL, bucket=3, balance=350_000_000,
        secured=True, ptp_broken=False, contact_attempts=2,
        right_party_contact=True,
    ),
    "retail_vip_soft_touch": Account(
        "E07", Segment.RETAIL, bucket=2, balance=60_000_000,
        secured=True, ptp_broken=False, contact_attempts=0,
        right_party_contact=True, is_vip=True,
    ),
    "retail_fallback_bucket1": Account(
        "E08", Segment.RETAIL, bucket=1, balance=15_000_000,
        secured=True, ptp_broken=False, contact_attempts=0,
        right_party_contact=True,
    ),
    "corporate_covenant_breach": Account(
        "E09", Segment.CORPORATE, bucket=0, balance=20_000_000_000,
        secured=True, ptp_broken=False, contact_attempts=0,
        right_party_contact=True, covenant_breach=True,
    ),
    "corporate_rating_downgrade": Account(
        "E10", Segment.CORPORATE, bucket=1, balance=10_000_000_000,
        secured=True, ptp_broken=False, contact_attempts=0,
        right_party_contact=True, rating_downgrade_notch=2,
    ),
    "corporate_default_legal": Account(
        "E11", Segment.CORPORATE, bucket=3, balance=5_000_000_000,
        secured=False, ptp_broken=False, contact_attempts=0,
        right_party_contact=True,
    ),
    "corporate_fallback": Account(
        "E12", Segment.CORPORATE, bucket=1, balance=2_000_000_000,
        secured=True, ptp_broken=False, contact_attempts=0,
        right_party_contact=True,
    ),
}


# ---------------------------------------------------------------------------
# 2) Sinh portfolio ngẫu nhiên quy mô lớn — dùng seed để tái lập kết quả
# ---------------------------------------------------------------------------

def generate_portfolio(n: int = 500, seed: int = 42) -> list[Account]:
    """Sinh ngẫu nhiên n account, pha trộn retail/corporate và các cờ đặc biệt.

    Xác suất các cờ được đặt ở mức thấp (5-10%) để mô phỏng thực tế: đa số
    account là trường hợp "thường", chỉ một phần nhỏ rơi vào edge-case.
    """
    rng = random.Random(seed)
    accounts = []

    for i in range(n):
        segment = Segment.CORPORATE if rng.random() < 0.15 else Segment.RETAIL
        bucket = rng.choices([0, 1, 2, 3], weights=[55, 20, 15, 10])[0]

        if segment == Segment.RETAIL:
            acc = Account(
                account_id=f"R{i:05d}",
                segment=segment,
                bucket=bucket,
                balance=rng.uniform(5_000_000, 500_000_000),
                secured=rng.random() < 0.4,
                ptp_broken=rng.random() < 0.1,
                contact_attempts=rng.randint(0, 5),
                right_party_contact=rng.random() < 0.6,
                is_vip=rng.random() < 0.05,
                hardship_flag=rng.random() < 0.03,
                bankruptcy_flag=rng.random() < 0.01,
            )
        else:
            acc = Account(
                account_id=f"C{i:05d}",
                segment=segment,
                bucket=bucket,
                balance=rng.uniform(1_000_000_000, 50_000_000_000),
                secured=rng.random() < 0.7,
                ptp_broken=False,
                contact_attempts=rng.randint(0, 2),
                right_party_contact=True,
                covenant_breach=rng.random() < 0.08,
                rating_downgrade_notch=rng.choices([0, 1, 2, 3], weights=[70, 15, 10, 5])[0],
            )
        accounts.append(acc)

    return accounts


def export_portfolio_csv(accounts: list[Account], path: str = "mock_portfolio.csv") -> None:
    """Xuất portfolio ra CSV — hữu ích khi muốn kiểm tra bằng tay hoặc nạp vào pandas."""
    fieldnames = list(Account.__dataclass_fields__.keys())
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for acc in accounts:
            row = {k: getattr(acc, k) for k in fieldnames}
            row["segment"] = acc.segment.value
            writer.writerow(row)


if __name__ == "__main__":
    portfolio = generate_portfolio(n=500, seed=42)
    out_path = Path(__file__).parent / "mock_portfolio.csv"
    export_portfolio_csv(portfolio, str(out_path))
    print(f"Đã sinh {len(portfolio)} account -> {out_path}")
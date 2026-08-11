# Tier 1: Collections Maturity Framework — Rule Engine

## Tổng quan

Repo này triển khai **bậc 1a (Tier 1)** của framework quản lý collections maturity.
Mục tiêu: phân loại và gán chiến lược xử lý cho từng khoản nợ dựa trên nhiều chiều
dữ liệu, **không chỉ dựa vào DPD bucket**.

## Cấu trúc dự án

```
tier1-rules-rollrate/
├── rule_engine.py      # Core engine (dataclass Account, Rule, assign_treatment)
├── mock_data.py        # Dữ liệu edge-case + generator portfolio ngẫu nhiên
└── test_rule_engine.py # pytest suite
```

## Nội dung cốt lõi của Tier 1

Tier 1 là bước đầu tiên, tập trung vào **logic phân loại dựa trên luật (rule-based)**.
Các yếu tố được cân nhắc ngoài DPD bucket:

- **Compliance/Hardship** (tuyệt đối, override mọi thứ)
- **Tài sản đảm bảo** (secured/unsecured) — ảnh hưởng đến chiến lược thu hồi
- **Promise-to-Pay (PTP)** — lịch sử hứa trả
- **Trạng thái liên hệ (RPC)** — đã tiếp cận đúng người chưa
- **Phân khúc quan hệ** (VIP) — giữ quan hệ hay thu hồi nhanh
- **Riêng Corporate**: covenant breach, rating downgrade nội bộ

---

## Phần cần chú ý nhất: Các nhóm RULE

### 1. Compliance Override — TUYỆT ĐỐI, KHÔNG OVERRIDE ĐƯỢC

```python
def compliance_override(acc: Account) -> Optional[str]:
    if acc.bankruptcy_flag:
        return "dung_moi_lien_he_ngoai_toa_an"
    if acc.hardship_flag:
        return "chuyen_chuong_trinh_ho_tro"
```

**Điểm chú ý quan trọng nhất:**

- Đây là **lớp ưu tiên cao nhất**, luôn được kiểm tra đầu tiên trong `assign_treatment()`
- Không rule nào — dù segment, priority hay business logic — có thể vượt qua lớp này
- Khi thêm flag mới (ví dụ: tử vong, fraud, phas tạm), cần đặt vào đây
- **Trong thực tế:** Nếu hệ thống production quên kiểm tra `bankruptcy_flag`, có thể dẫn đến liên hệ khách hàng đang trong thủ tục phá sản → vi phạm pháp lý nghiêm trọng

---

### 2. Retail Rules

| Priority | Tên Rule | Điều kiện | Action | Ý nghĩa |
|----------|----------|-----------|--------|---------|
| **5** | `vip_soft_touch` | `is_vip=True && bucket<=2` | `lien_he_qua_relationship_manager` | VIP chưa quá xấu → giữ quan hệ qua RM |
| **10** | `ptp_broken_escalate` | `ptp_broken=True && bucket>=2` | `goi_dien_uu_tien_cao` | Vỡ hẹn + 60+ DPD → escalate nhanh hơn |
| **20** | `no_rpc_switch_channel` | `bucket>=1 && !rpc && attempts>=3` | `chuyen_kenh_sms_email` | Gọi 3 lần không tiếp cận được → đổi kênh |
| **30** | `unsecured_high_balance_legal` | `bucket==3 && !secured && balance>300M` | `chuyen_phap_ly` | Không tài sản + 90+ DPD + dư nợ lớn → pháp lý |
| **31** | `secured_bucket3_repossession_review` | `bucket==3 && secured` | `xem_xet_thu_hoi_tai_san` | Có tài sản đảm bảo → thu hồi tài sản trước pháp lý |
| **90** | `standard_bucket1` | `bucket==1` | `sms_nhac_no` | Fallback 30 DPD |
| **91** | `standard_bucket2` | `bucket==2` | `goi_dien` | Fallback 60 DPD |

#### Điểm chú ý cực kỳ quan trọng trong Retail:

**A. VIP ưu tiên cao hơn cả PTP vỡ hẹn (Priority 5 vs 10)**
- Một khách VIP dù đã vỡ hẹn (ptp_broken=True, bucket=2) vẫn được xử lý qua **Relationship Manager** thay vì call-center escalate
- Điều này phản ánh **giá trị quan hệ lâu dài > rủi ro ngắn hạn**
- Nếu đảo ngược ưu tiên, có thể mất khách VIP vĩnh viễn chỉ vì một lần vỡ hẹn

**B. Tại sao Unsecured Legal (30) cao hơn Secured Repossession (31)?**
- Logic: **rủi ro mất vốn > rủi ro thiếu tài sản**
- Không có tài sản đảm bảo → khả năng thu hồi thấp → phải chuyển pháp lý ngay
- Có tài sản → còn cơ hội thu hồi tài sản, không cần pháp lý ngay lập tức
- **Khoảng cách priority chỉ 1 điểm**: thể hiện ưu tiên sát sao, nhưng unsecured vẫn cao hơn

**C. No RPC Switch Channel yêu cầu cả 3 điều kiện đồng thời**
- `bucket >= 1` (không áp dụng cho current)
- `not right_party_contact` (chưa tiếp cận đúng người)
- `contact_attempts >= 3` (đã thử ít nhất 3 lần)
- Thiếu một trong ba → rule không khớp, tiếp tục xuống priority thấp hơn

---

### 3. Corporate Rules

| Priority | Tên Rule | Điều kiện | Action | Ý nghĩa |
|----------|----------|-----------|--------|---------|
| **10** | `covenant_breach_early_warning` | `covenant_breach=True && bucket==0` | `canh_bao_som_relationship_manager` | Vi phạm covenant dù chưa trễ hạn |
| **15** | `rating_downgrade_watch` | `rating_downgrade_notch>=2` | `dua_vao_danh_sach_theo_doi_dac_biet` | Hạ rating >=2 notch → Special Mention |
| **30** | `corporate_bucket_default_legal` | `bucket==3` | `chuyen_workout_phap_ly` | 90+ DPD → workout/legal |
| **90** | `corporate_standard` | `bucket>=1` | `lam_viec_voi_relationship_manager` | Fallback: mọi delinquency đều qua RM |

#### Điểm chú ý cực kỳ quan trọng trong Corporate:

**A. Covenant breach kích hoạt ngay cả khi bucket=0 (chưa trễ hạn)**
- Đây là điểm **cốt lõi của risk-based approach**: rủi ro tiềm ẩn có thể xuất hiện trước khi DPD phản ánh
- Nếu chỉ dựa vào DPD, doanh nghiệp vi phạm covenant nhưng vẫn trả đúng hạn sẽ bị bỏ sót
- **Trong thực tế:** Covenant breach thường là dấu hiệu sớm của khủng hoảng tài chính

**B. Rating downgrade không liên quan đến DPD bucket**
- Hạ rating nội bộ >=2 notch → vào danh sách theo dõi đặc biệt, **dù đang current**
- Phản ánh: risk rating nội bộ có tín hiệu sớm hơn DPD
- Không có `bucket==0` trong điều kiện → hoạt động với mọi DPD

**C. Không có rule fallback cho corporate bucket=0**
- Corporate current (bucket 0) và không có covenant breach hoặc downgrade → `"khong_can_thiep"`
- Điều này đúng: doanh nghiệp đang trả đúng hạn không cần collections

---

### 4. Cách Rule Engine Hoạt Động ( assign_treatment )

```python
def assign_treatment(acc: Account) -> tuple[str, str]:
    # Bước 1: Kiểm tra compliance override (tuyệt đối)
    override = compliance_override(acc)
    if override:
        return override, "compliance_override"

    # Bước 2: Chọn ruleset theo segment
    ruleset = CORPORATE_RULES if acc.segment == Segment.CORPORATE else RETAIL_RULES

    # Bước 3: Duyệt theo priority tăng dần, lấy rule đầu tiên match
    for rule in sorted(ruleset, key=lambda r: r.priority):
        if rule.condition(acc):
            return rule.action, rule.name

    # Bước 4: Không rule nào match
    return "khong_can_thiep", "no_match"
```

**Điểm chú ý kiến trúc:**

- **First-match wins**: Rule được sắp xếp theo priority, lấy rule đầu tiên có condition đúng
- Không phải "tất cả rule match" mà là "rule quan trọng nhất match"
- Điều này giống pattern **decision table / rule chain** trong Drools / Business Rules Engines
- Ưu điểm: dễ hiểu, dễ debug, dễ thêm rule mới bằng cách chèn vào đúng vị trí priority

---

## Chạy dự án với `uv` (được khuyến nghị)

### Bước 1: Cài đặt môi trường

```bash
uv venv                           # Tạo .venv
uv pip install pytest             # Cài pytest để test
```

Hoặc dùng `pyproject.toml`:

```bash
uv sync --extra test              # Cài tất cả dev dependencies
```

### Bước 2: Chạy tests

```bash
uv run pytest                     # Chạy tất cả tests
uv run pytest -v                  # Chi tiết từng test case
uv run pytest --tb=short          # Traceback ngắn gọn
```

### Bước 3: Chạy demo

```bash
uv run python tier1-rules-rollrate/rule_engine.py
uv run python tier1-rules-rollrate/mock_data.py
```

### Bước 4: Sinh portfolio ngẫu nhiên để phân tích

```python
uv run python -c "
from tier1_rules_rollrate.mock_data import generate_portfolio, export_portfolio_csv
portfolio = generate_portfolio(n=500, seed=42)
export_portfolio_csv(portfolio, 'mock_portfolio.csv')
print(f'Generated {len(portfolio)} accounts')
"
```

---

## Giải thích Test Suite

File `test_rule_engine.py` kiểm tra đầy đủ:

1. **Compliance override**: bankruptcy và hardship luôn thắng
2. **Tất cả edge-case accounts** trong `mock_data.py`
3. **Priority ordering**: VIP thắng PTP broken, unsecured legal thắng secured repossession
4. **Corporate early warning**: covenant breach kích hoạt ở bucket 0, downgrade không phụ thuộc DPD
5. **Fallback**: bucket 0 không có rule → `"khong_can_thiep"`

---

## Hướng phát triển lên Tier 2+

Tier này chỉ dùng **rule-based static** (hard-coded priorities). Các tier tiếp theo có thể:

- **Tier 2**: Machine learning — dự đoán xác suất hồi phục, gán chiến lược dựa trên expected value
- **Tier 3**: Multi-armed bandit — thử nghiệm chiến lược động, tối ưu phân bổ nguồn lực
- **Tier 4**: Simulation + optimization — mô phỏng toàn bộ portfolio, tối ưu theo tổng portfolio value

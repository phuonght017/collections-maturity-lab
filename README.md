# Collections Maturity Framework

Framework phát triển khả năng quản lý rủi ro collections theo 6 bậc thang (tiers),
từ rule-based đơn giản đến tối ưu tuần tự dựa trên reinforcement learning.

## Tổng quan 6 Tier

| Tier | Tên | Trạng thái | Mô tả |
|------|-----|-----------|-------|
| **1** | Rules + Roll-rate | Đã implement | Phân loại dựa trên luật (rule-based), ma trận chuyển tiếp Markov, chọn ngưỡng bad |
| **2** | Behavioral Scorecard | Đã implement | Xây dựng scorecard từ dữ liệu hành vi khách hàng (WoE, IV, logistic regression) |
| **3** | Champion/Challenger | *(đang phát triển)* | Thử nghiệm so sánh các chiến lược (A/B testing chiến lược collections) |
| **4** | Uplift / CATE | *(đang phát triển)* | Ước lượng hiệu quả điều trị (Conditional Average Treatment Effect) để cá thể hóa chiến lược |
| **5** | Tối ưu dưới ràng buộc | *(đang phát triển)* | Phân bổ nguồn lực collections tối ưu theo ràng buộc budget, nhân sự, SLA |
| **6** | Tuần tự (MDP, RL) | *(đang phát triển)* | Dynamic collectability — tối ưu chính sách collections theo thời gian qua Markov Decision Process và Reinforcement Learning |

---

## Tier 1: Rules + Roll-rate

### Mục tiêu
Phân loại và gán chiến lược xử lý cho từng khoản nợ dựa trên nhiều chiều dữ liệu,
**không chỉ dựa vào DPD bucket**. Kết hợp với mô hình roll-rate Markov để dự báo
migration giữa các trạng thái DPD.

### Cấu trúc
```
tier1-rules-rollrate/
├── rule_engine.py          # Core engine (Account, Rule, assign_treatment)
├── mock_data.py            # Dữ liệu edge-case + generator portfolio
├── test_rule_engine.py     # pytest suite
└── bad_threshold_exercises.ipynb  # Bài tập: ma trận Markov, MLE, cure-rate, fundamental matrix
```

### Nội dung chính

**1. Rule Engine**
- **Compliance Override** (tuyệt đối): Bankruptcy, hardship
- **Retail Rules**: VIP soft-touch, PTP broken escalate, no-RPC switch channel, unsecured legal, secured repossession
- **Corporate Rules**: Covenant breach early warning, rating downgrade watch, corporate default legal

**2. Roll-rate Matrix & Markov Chain**
- Sinh dữ liệu panel giả lập theo Markov chain
- MLE ước lượng ma trận chuyển tiếp: `p_ij_hat = n_ij / n_i`
- Fundamental matrix `N = (I - Q)^-1` cho ultimate loss probability

**3. Chọn ngưỡng bad**
- **Cure-rate curve**: xác suất quay về Current trong 1 bước
- **Ultimate-loss probability**: qua fundamental matrix (rigorous hơn cure-rate 1-bước)

**4. Bài tập (BT01–BT04)**
- BT01: So sánh ma trận ước lượng vs ma trận gốc — chứng minh sparse data làm nhiễu MLE
- BT02: Exponential smoothing (`alpha=0.3`) khi có cú sốc (shock window)
- BT03: Cure-rate vs ultimate-loss curve — chọn ngưỡng bad
- BT04: Sparse data ở sub-population corporate (<50 record/kỳ)

**5. Dự báo Portfolio**
`v_{t+1} = v_t @ P` — dự báo phân bố portfolio bước tiếp theo.

### Chạy Tier 1
```bash
pip install -e .
pytest tier1-rules-rollrate/test_rule_engine.py -v
```

---

## Tier 2: Behavioral Scorecard

### Mục tiêu
Xây dựng **Behavioral Scorecard** — mô hình đánh giá rủi ro dựa trên hành vi
quan sát được của khách hàng hiện tại (đang trong vòng đời tài khoản),
khác với Application Scorecard dùng thông tin đăng ký.

| Khía cạnh | Application | Behavioral |
|-----------|-------------|------------|
| Dữ liệu | Thông tin đăng ký, bureau | Hành vi sử dụng tài khoản |
| Thời điểm | Trước khi cấp tín dụng | Trong vòng đời tài khoản |
| Mục đích | Quyết định cấp/chốt | Quản lý rủi ro, giới hạn, thu hồi |
| Cập nhật | Ít thường xuyên | Thường xuyên (hàng tháng) |

### Cấu trúc
```
tier2-scorecard/
├── requirements.txt        # Dependencies: numpy, pandas, sklearn, optbinning, matplotlib, seaborn
├── behavioral_scorecard.py   # Notebook-style script (.py với cell markers)
├── behavioral_scorecard.ipynb # (sau khi convert)
└── convert_to_ipynb.py     # Chuyển .py sang .ipynb
```

### Nội dung chính

**1. Sinh dữ liệu giả lập**
Portfolio 12,000 account với latent risk factor ~ N(0,1) tạo tương quan tự nhiên
cho các biến hành vi:
- `tenure_months`: Thời gian quan hệ
- `util_ratio`: Tỷ lệ sử dụng hạn mức
- `num_delq_30_60` / `num_delq_90plus`: Số lần quá hạn
- `max_delq_12m`: Mức quá hạn tối đa 12 tháng
- `avg_payment_ratio`: Tỷ lệ thanh toán / tối thiểu
- `num_inquiries_6m`: Kiểm tra tín dụng
- `dti`: Debt-to-income
- `income_annual`: Thu nhập hàng năm

**2. Feature Engineering**
Tạo biến phái sinh: `high_util_flag`, `low_payment_flag`, `severe_delq_flag`,
`any_delq_flag`, `tenure_years`, `log_income`.

**3. Optimal Binning & WoE/IV**
- `optbinning.OptimalBinning`: Phân nhóm tối ưu (solver=cp) cho từng biến
- `optbinning.BinningProcess`: Xử lý hàng loạt features
- Weight of Evidence (WoE): `ln(G_i/G_total / B_i/B_total)`
- Information Value (IV): Đánh giá sức mạnh dự báo từng feature

**4. Feature Selection**
- Lọc theo IV threshold (`>= 0.02`)
- Kiểm tra multicollinearity qua correlation matrix (flag |corr| > 0.8)

**5. Pipeline đã implement**
```python
# Mock data -> Feature engineering -> Binning -> WoE transform -> Feature selection
# (Score scaling PDO 300-850, discrimination metrics, calibration — đang phát triển)
```

### Chạy Tier 2
```bash
cd tier2-scorecard
pip install -r requirements.txt
jupyter notebook
```

Hoặc tạo kernel riêng:
```bash
python -m ipykernel install --user --name tier2-scorecard --display-name "Python (tier2-scorecard)"
```

---

## Tier 3: Champion / Challenger

*(Đang phát triển)*

So sánh hiệu quả các chiến lược collections qua thử nghiệm song song:
- Champion: Chiến lược hiện tại (baseline)
- Challenger: Chiến lược mới cần thử nghiệm

Phương pháp: A/B testing hoặc multi-armed bandit với metrics về
cure rate, cost-per-dollar-collected, và customer experience.

---

## Tier 4: Uplift / CATE (Conditional Average Treatment Effect)

*(Đang phát triển)*

Không phải mọi khách hàng đều phản ứng như nhau với cùng một chiến lược collections.
Tier này ước lượng hiệu quả điều trị (treatment effect) theo từng cá nhân
dựa trên meta-learners (S-learner, T-learner, X-learner) để cá thể hóa chiến lược.

---

## Tier 5: Tối ưu dưới ràng buộc (Constrained Optimization)

*(Đang phát triển)*

Phân bổ nguồn lực collections (thời gian agent, chi phí, số lượng cuộc gọi SMS)
tối ưu theo ràng buộc budget, nhân sự, và SLA.

Công cụ: Linear/Integer programming (scipy.optimize, cvxpy, or-tools)
để giải bài toán phân bổ tối đa hóa tổng thu hồi dưới ràng buộc.

---

## Tier 6: Tuần tự — MDP & Reinforcement Learning

*(Đang phát triển)*

Tối ưu chính sách collections theo thời gian qua **Markov Decision Process (MDP)**
và **Reinforcement Learning** (dynamic programming, Q-learning, policy gradient).

Mục tiêu: Tìm chiến lược *tối ưu tuần tự* thay vì quyết định tĩnh tại một thời điểm,
cân bằng giữa thu hồi ngay và duy trì quan hệ khách hàng dài hạn.

---

## Setup môi trường

Dùng virtual environment riêng cho từng tier (khuyến nghị):

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate

# Tier 1
pip install -e ".[test]"

# Tier 2
cd tier2-scorecard && pip install -r requirements.txt
```

---

## Tiêu chuẩn Code Quality

- `pytest` cho tất cả tier
- Phân biệt rõ: rule-based (Tier 1) vs model-based (Tier 2+)
- Tất cả notebooks đều có markdown giải thích kèm công thức toán học
- Kiểm tra type hints và docstrings cho module Python

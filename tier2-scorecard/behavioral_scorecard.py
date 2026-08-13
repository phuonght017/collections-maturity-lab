# %% [markdown]
# # Tier 2: Behavioral Scorecard Model
#
# Notebook này trình bày end-to-end quy trình xây dựng một **Behavioral Scorecard** — mô hình đánh giá rủi ro tín dụng dựa trên hành vi quan sát được của khách hàng hiện tại.
#
# ### Sự khác biệt Application vs Behavioral Scorecard
# | Khía cạnh | Application | Behavioral |
# |-----------|-------------|------------|
# | Dữ liệu | Thông tin đăng ký, bureau | Hành vi sử dụng tài khoản |
# | Thời điểm | Trước khi cấp tín dụng | Trong vòng đời tài khoản |
# | Mục đích | Quyết định cấp/chốt | Quản lý rủi ro, giới hạn, thu hồi |
# | Cập nhật | Ít thường xuyên | Thường xuyên (hàng tháng) |
#
# ### Nội dung chính
# 1. Mock data: Sinh dữ liệu tín dụng giả lập
# 2. Tiền xử lý: Feature engineering và Labeling
# 3. Binning & WoE/IV: Phân nhóm tối ưu, Weight of Evidence, Information Value
# 4. Feature Selection: Lọc biến dựa trên IV
# 5. Modeling: Logistic Regression trên WoE-transformed features
# 6. Score Scaling: Chuyển P_bad sang thang điểm 300-850 (PDO method)
# 7. Discrimination: AUC-ROC, Gini, KS, Lift by decile
# 8. Calibration: Hosmer-Lemeshow, Brier Score, Calibration Curve
# 9. Scorecard Summary: Phân tích phân phối điểm
#
# %%
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from sklearn.model_selection import train_test_split
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score, roc_curve, brier_score_loss
from scipy import stats
import warnings
warnings.filterwarnings('ignore')

RANDOM_STATE = 42
np.random.seed(RANDOM_STATE)

print("Imports done. Random seed set.")

# %% [markdown]
# ## 1. Mock Data Generation
#
# Sinh portfolio tín dụng giả lập với các đặc trưng hành vi điển hình.
#
# ### Các biến hành vi
# | Feature | Mô tả | Loại |
# |---------|-------|------|
# | `tenure_months` | Thời gian quan hệ (tháng) | Liên tục |
# | `util_ratio` | Tỷ lệ sử dụng hạn mức | Liên tục |
# | `num_delq_30_60` | Số lần quá hạn 30-60 ngày | Rời rạc |
# | `num_delq_90plus` | Số lần quá hạn 90+ ngày | Rời rạc |
# | `max_delq_12m` | Mức quá hạn tối đa 12 tháng | Rời rạc |
# | `avg_payment_ratio` | Tỷ lệ thanh toán/so tiền tối thiểu | Liên tục |
# | `num_inquiries_6m` | Số lần kiểm tra tín dụng (6 tháng) | Rời rạc |
# | `dti` | Tỷ lệ nợ/thu nhập | Liên tục |
# | `income_annual` | Thu nhập hàng năm | Liên tục |
#
# ### Cơ chế sinh
# Mỗi khách hàng có **latent risk factor** ~ N(0,1), tạo tương quan tự nhiên giữa các biến.
# Hàm logistic với nhiễu tạo ra P_bad thực tế.
#
# %%
def generate_behavioral_data(n=12000, random_state=42):
    np.random.seed(random_state)
    latent_risk = np.random.standard_normal(n)

    tenure_months = np.clip(np.random.exponential(36, n) + 6, 6, 360)
    util_ratio = np.clip(np.random.beta(2.5, 6, n) + latent_risk * 0.05, 0.01, 1.0)
    num_delq_30_60 = np.random.poisson(np.clip(0.5 + 0.3 * latent_risk, 0.1, 5))
    num_delq_90plus = np.random.poisson(np.clip(0.15 + 0.2 * latent_risk, 0.05, 3))
    max_delq_12m = np.clip(np.random.poisson(np.clip(0.3 + 0.4 * latent_risk, 0, 6)), 0, 6)
    avg_payment_ratio = np.clip(np.random.gamma(5, 0.35, n) - latent_risk * 0.15, 0.1, 5.0)
    num_inquiries_6m = np.random.poisson(np.clip(0.8 + 0.2 * latent_risk, 0, 15))
    dti = np.clip(np.random.beta(2.5, 7, n) * 0.8 + latent_risk * 0.03, 0.01, 0.85)
    income_annual = np.clip(np.random.lognormal(10.85, 0.45, n), 15000, 600000)

    logit = (
        -3.0
        + 0.005 * (tenure_months - 36)
        + 0.6 * util_ratio
        + 0.3 * num_delq_30_60
        + 0.7 * num_delq_90plus
        + 0.15 * max_delq_12m
        - 0.35 * avg_payment_ratio
        + 0.08 * num_inquiries_6m
        + 0.8 * dti
        - 0.000005 * income_annual
        + 0.35 * latent_risk
        + np.random.normal(0, 0.3, n)
    )
    prob_bad = 1 / (1 + np.exp(-logit))
    bad_flag = np.random.binomial(1, prob_bad)

    df = pd.DataFrame({
        'customer_id': range(1, n + 1),
        'tenure_months': np.round(tenure_months, 1),
        'util_ratio': np.round(util_ratio, 3),
        'num_delq_30_60': num_delq_30_60.astype(int),
        'num_delq_90plus': num_delq_90plus.astype(int),
        'max_delq_12m': max_delq_12m.astype(int),
        'avg_payment_ratio': np.round(avg_payment_ratio, 2),
        'num_inquiries_6m': num_inquiries_6m.astype(int),
        'dti': np.round(dti, 3),
        'income_annual': np.round(income_annual, 0),
        'bad_flag': bad_flag.astype(int)
    })
    return df


df = generate_behavioral_data()
print(f"Shape: {df.shape}")
print(f"Bad rate: {df['bad_flag'].mean():.2%}")
df.head()

# %% [markdown]
# ## 2. Preprocessing: Feature Engineering và Labeling
#
# ### Labeling (Định nghĩa biến mục tiêu)
# - **Observation window**: 12 tháng gần nhất
# - **Performance window**: Thời gian theo dõi default
# - **Bad definition**: 90+ DPD (Days Past Due) hoặc write-off/default
#
# ### Feature Engineering
# Tạo các biến phái sinh từ biến gốc.
#
# %%
# Train-test split
target = 'bad_flag'
df_train, df_test = train_test_split(
    df, test_size=0.3, random_state=RANDOM_STATE, stratify=df[target]
)

# Feature engineering
def engineer_features(df):
    df = df.copy()
    df['high_util_flag'] = (df['util_ratio'] > 0.9).astype(int)
    df['low_payment_flag'] = (df['avg_payment_ratio'] < 1.0).astype(int)
    df['severe_delq_flag'] = (df['num_delq_90plus'] > 0).astype(int)
    df['any_delq_flag'] = ((df['num_delq_30_60'] > 0) | (df['num_delq_90plus'] > 0)).astype(int)
    df['tenure_years'] = df['tenure_months'] / 12
    df['log_income'] = np.log(df['income_annual'])
    return df


df_train = engineer_features(df_train)
df_test = engineer_features(df_test)

feature_cols = [
    'tenure_months', 'util_ratio', 'num_delq_30_60', 'num_delq_90plus',
    'max_delq_12m', 'avg_payment_ratio', 'num_inquiries_6m', 'dti',
    'high_util_flag', 'low_payment_flag', 'severe_delq_flag',
    'any_delq_flag', 'tenure_years', 'log_income'
]

print(f"Train: {len(df_train)} | Test: {len(df_test)}")
print(f"Train bad rate: {df_train[target].mean():.2%}")
print(f"Test bad rate:  {df_test[target].mean():.2%}")
print(f"\nFeatures ({len(feature_cols)}):")
for f in feature_cols:
    print(f"  {f}")

# %% [markdown]
# ## 3. Optimal Binning và WoE/IV
#
# ### Optimal Binning
# Sử dụng `optbinning` để phân nhóm tối ưu. Mục tiêu:
# - Mỗi bin có đủ quan sát
# - IV tối đa hóa
# - Bad rate đơn điệu qua các bins
#
# ### Weight of Evidence (WoE)
# $$WoE_i = \ln\left(\frac{G_i / G_{total}}{B_i / B_{total}}\right)$$
# | WoE | Ý nghĩa |
# |-----|---------|
# | > 0 | Bin này good nhiều hơn bad (ít rủi ro) |
# | = 0 | Không có sức mạnh dự báo |
# | < 0 | Bin này bad nhiều hơn good (nhiều rủi ro) |
#
# ### Information Value (IV)
# $$IV = \sum_i (pctGood_i - pctBad_i) \times WoE_i$$
# | IV | Sức mạnh |
# |----|----------|
# | < 0.02 | Không có |
# | 0.02-0.1 | Yếu |
# | 0.1-0.3 | Trung bình |
# | 0.3-0.5 | Mạnh |
# | > 0.5 | Cần kiểm tra |
#
# %%
# Optimal binning với optbinning
from optbinning import OptimalBinning, BinningProcess

# Binning cho một feature mẫu
optb_util = OptimalBinning(name="util_ratio", dtype="numerical", solver="cp")
optb_util.fit(df_train["util_ratio"].values, df_train[target].values)
print("=== Binning table: util_ratio ===")
print(optb_util.binning_table.build())
optb_util.binning_table.plot(metric="event_rate")
plt.title("Bad Rate by Utilization Ratio Bin")
plt.tight_layout()
plt.show()

# Binning process cho tất cả features
cat_features = ['high_util_flag', 'low_payment_flag', 'severe_delq_flag', 'any_delq_flag']
binning_process = BinningProcess(
    variable_names=feature_cols,
    categorical_variables=cat_features
)
binning_process.fit(df_train[feature_cols], df_train[target])

# Transform sang WoE
X_train_woe = pd.DataFrame(
    binning_process.transform(df_train[feature_cols], metric="woe"),
    columns=feature_cols
)
X_test_woe = pd.DataFrame(
    binning_process.transform(df_test[feature_cols], metric="woe"),
    columns=feature_cols
)

# Tính IV
binning_summary = binning_process.summary()
iv_summary = binning_summary[['name', 'n_bins', 'iv']].copy()
iv_summary = iv_summary.sort_values('iv', ascending=False)


def iv_strength(iv):
    if iv < 0.02:
        return "Unpredictive"
    elif iv < 0.1:
        return "Weak"
    elif iv < 0.3:
        return "Medium"
    elif iv < 0.5:
        return "Strong"
    else:
        return "Suspicious"


iv_summary['strength'] = iv_summary['iv'].apply(iv_strength)
print("\n=== Information Value by Feature ===")
print(iv_summary.to_string(index=False))

# Plot IV
plt.figure(figsize=(10, 6))
colors = ['red' if iv < 0.02 else 'orange' if iv < 0.1 else 'green' if iv < 0.3 else 'blue'
          for iv in iv_summary['iv']]
plt.barh(iv_summary['name'], iv_summary['iv'], color=colors)
plt.axvline(x=0.02, color='black', linestyle='--', label='IV threshold = 0.02')
plt.xlabel('Information Value')
plt.title('Information Value by Feature')
plt.legend()
plt.tight_layout()
plt.show()

# %% [markdown]
# ## 4. Feature Selection
#
# Lọc biến theo IV threshold và kiểm tra đa cộng tuyến (multicollinearity).
#
# %%
iv_threshold = 0.02
selected_features = iv_summary[iv_summary['iv'] >= iv_threshold]['name'].tolist()

print(f"Selected {len(selected_features)} features (IV >= {iv_threshold}):")
for f in selected_features:
    iv_val = iv_summary[iv_summary['name'] == f]['iv'].values[0]
    strength = iv_summary[iv_summary['name'] == f]['strength'].values[0]
    print(f"  {f:30s}  IV={iv_val:.4f}  ({strength})")

# Kiểm tra correlation
if len(selected_features) > 1:
    corr_matrix = X_train_woe[selected_features].corr()
    print("\nCorrelation matrix (selected WoE features):")
    print(corr_matrix.round(2))

    high_corr = []
    for i in range(len(corr_matrix.columns)):
        for j in range(i + 1, len(corr_matrix.columns)):
            c = corr_matrix.iloc[i, j]
            if abs(c) > 0.8:
                high_corr.append((corr_matrix.columns[i], corr_matrix.columns[j], c))
    if high_corr:
        print("\nHigh correlation pairs (|corr| > 0.8):")
        for f1, f2, c in high_corr:
            print(f"  {f1} <-> {f2}: {c:.3f}")
    else:
        print("\nNo high correlation pairs found.")


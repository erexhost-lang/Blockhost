# 🍋 Lemon Squeezy Merchant & Variant Setup Guide
### One Product, Two Purchase Variants: Personal ($29) & Reseller ($499+)

This guide details how to configure Lemon Squeezy to sell BlockHost as **one product with two purchase variants**, attaching the respective release packages and configuring variant license verification.

---

### STEP 1: Create the Main Product
1. Log in to [https://app.lemonsqueezy.com](https://app.lemonsqueezy.com).
2. Go to **Products** $\rightarrow$ **+ New Product**.
3. **Product Name:** `BlockHost — Self-Hosted PaaS & Cloud Node Orchestrator`
4. **Description:** Copy from [`PRODUCT_DESCRIPTION.md`](../PRODUCT_DESCRIPTION.md).
5. **Product Type:** Digital Download.

---

### STEP 2: Configure the Two Variants

Under the product's **Variants** tab, create two distinct variants:

#### Variant 1: `Personal Edition`
1. **Variant Name:** `Personal Edition (Single-Owner, Own Apps & Direct Clients)`
2. **Pricing Model:** Single payment (One-Time).
3. **Price:** **$29.00 USD**.
4. **License Keys:**
   - Toggle **Issue license keys** to **ON**.
   - **Activation Limit:** Set to **3**.
5. **Attached Files:**
   - Upload: `dist/blockhost-personal-v1.0.zip`
   - Display Name: `BlockHost-Personal-v1.0.zip`
6. Note the numeric **Variant ID** from the variant edit URL (e.g. `111111`).

#### Variant 2: `Reseller Edition`
1. **Variant Name:** `Reseller Edition (Commercial Hosting Business & Multi-Tenant)`
2. **Pricing Model:** Single payment (One-Time).
3. **Price:** **$499.00 USD** (or custom commercial price).
4. **License Keys:**
   - Toggle **Issue license keys** to **ON**.
   - **Activation Limit:** Set to **5**.
5. **Attached Files:**
   - Upload: `dist/blockhost-reseller-v1.0.zip`
   - Display Name: `BlockHost-Reseller-v1.0.zip`
6. Note the numeric **Variant ID** from the variant edit URL (e.g. `222222`).

---

### STEP 3: Configure `src/blockhost_backend/release_config.json`

Add the store, product, and variant IDs to `release_config.json`:
```json
{
  "store_id": 12345,
  "product_id": 67890,
  "personal_variant_id": 111111,
  "reseller_variant_id": 222222,
  "product_name": "BlockHost",
  "version": "1.0.0",
  "checkout_url": "https://blockhost.lemonsqueezy.com/checkout/buy/blockhost"
}
```

These values can also be passed via environment variables during automated CI/CD builds:
- `LEMON_STORE_ID`
- `LEMON_PRODUCT_ID`
- `LEMON_PERSONAL_VARIANT_ID`
- `LEMON_RESELLER_VARIANT_ID`

---

### STEP 4: Build Both Release ZIP Packages

Run the release builder for each edition:

```bash
# 1. Build the Personal Edition package
python scripts/build_lemon_release.py --edition personal

# 2. Build the Reseller Edition package
python scripts/build_lemon_release.py --edition reseller
```

This creates:
- `dist/blockhost-personal-v1.0.zip` (Personal edition: < 20 MB, compiled core, 19 core tables schema, no reseller code).
- `dist/blockhost-reseller-v1.0.zip` (Reseller edition: < 30 MB, compiled core, full 32 tables schema, all 6 compiled modules).

---

### STEP 5: Verification & Safety Checks

Each build automatically performs rigorous security and structural checks:
1. **Personal Edition Purity:** Verifies that zero reseller filenames or symbols (`billing.py`, `evacuator.py`, `node_migrator.py`, etc.) exist in `blockhost-personal-v1.0.zip`.
2. **Source Purge:** Verifies that proprietary `.py` and `.c` files for compiled `.so` modules are strictly excluded from both zips.
3. **Secret Scan:** Verifies zero leaked API keys, tokens, or local workstation home directory paths in files or compiled binary strings.
4. **Variant Guard:** When activated, `license_guard.py` ensures a Personal key cannot activate a Reseller build and vice-versa, displaying:
   `"This key is for a different edition. Download the correct build from your Lemon Squeezy orders."`

---

### STEP 6: Testing with Test Mode

1. Turn on **Test Mode** in Lemon Squeezy.
2. Complete test purchases for both variants.
3. Test Personal key with `dist/blockhost-personal-v1.0.zip`.
4. Test Reseller key with `dist/blockhost-reseller-v1.0.zip`.
5. Cross-test to verify variant rejection.
6. Once verified, toggle **Test Mode** to **Live**!

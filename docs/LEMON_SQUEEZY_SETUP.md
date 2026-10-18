# 🍋 Lemon Squeezy Setup & Merchant Guide
### Step-by-Step Guide to Selling the BlockHost Pro Kit

This guide walks you through the exact steps required in the Lemon Squeezy Merchant Dashboard to launch BlockHost Pro Kit as a one-time digital software purchase.

---

### STEP 1: Create Your Store
1. Go to [https://app.lemonsqueezy.com](https://app.lemonsqueezy.com) and log in.
2. Complete your merchant profile (Country, Payout Bank Account or PayPal, Business Name e.g. "BlockHost").
3. Note your **Store ID** from the URL or Store Settings (e.g., `https://app.lemonsqueezy.com/settings/stores/YOUR_STORE_ID`).

---

### STEP 2: Create the Product
1. In your dashboard sidebar, click **Products** $\rightarrow$ **+ New Product**.
2. **Product Name:** `BlockHost Pro Kit — Self-Hosted PaaS & Node Orchestrator`
3. **Description:** Copy the copy from [`PRODUCT_DESCRIPTION.md`](../PRODUCT_DESCRIPTION.md).
4. **Product Type:** Digital Download.

---

### STEP 3: Configure One-Time Pricing
1. Under **Pricing Model**, select **Single Payment** (One-Time).
2. Set your price:
   - Recommended Launch Price: **\$49.00** (or **\$79.00** regular).
3. Ensure "Tax category" is set to **Digital Goods / Software**.
4. Disable recurring subscriptions (do NOT select "Subscription").

---

### STEP 4: Attach the Digital Download Archive
1. In the **Files** section, click **Upload File**.
2. Select the built release zip:  
   `dist/blockhost-pro-kit-v1.0.zip`
3. Set the file display name to: `BlockHost-Pro-Kit-v1.0.zip`.

---

### STEP 5: Enable & Configure License Keys (Crucial)
1. Scroll down to the **License Keys** section.
2. Toggle **Issue license keys** to **ON**.
3. **Activation limit:** Set to **3** (allows the buyer to run on 1 Production VPS, 1 Staging server, and 1 local machine).
4. **License key format:** Default (UUID or Random alphanumeric).
5. Toggle **Truncate key** if desired for email receipts (the full key is always available in their Lemon Squeezy order portal).

---

### STEP 6: Copy Product ID & Store ID into release_config.json
1. After saving the product, inspect the Product settings page.
2. Note your numeric **Store ID** (e.g., `12345`) and **Product ID** (e.g., `67890`).
3. Update `src/blockhost_backend/release_config.json`:
   ```json
   {
     "store_id": 12345,
     "product_id": 67890,
     "variant_id": null,
     "product_name": "BlockHost Pro Kit",
     "version": "1.0.0",
     "checkout_url": "https://YOUR_STORE.lemonsqueezy.com/checkout/buy/PRODUCT_SLUG"
   }
   ```
4. Re-run `python scripts/build_lemon_release.py` so your release zip bakes in these IDs!

---

### STEP 7: Test with Lemon Squeezy Test Mode First
1. Enable **Test Mode** (toggle at top of Lemon Squeezy dashboard).
2. Perform a test checkout (uses Lemon Squeezy test credit card numbers).
3. Grab the generated test license key from your test order receipt.
4. Run the buyer smoke test:
   ```bash
   ./scripts/smoke_test_buyer_flow.sh "YOUR_TEST_LICENSE_KEY"
   ```
5. Verify that `/ping` returns 200 and the server boots cleanly.

---

### STEP 8: Go Live
1. Toggle **Test Mode** to **Live**.
2. Copy your live Checkout Link.
3. Share on X / Twitter, Product Hunt, GitHub, and Reddit!

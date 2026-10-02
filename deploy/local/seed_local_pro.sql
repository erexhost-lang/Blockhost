-- ============================================================================
-- Blockhost local billing seed (Vercel-style platform plans)
-- 1) Verifies the user's email (bypasses the OTP login gate locally)
-- 2) Grants an active Blockhost PRO subscription
--    (subscriptions.resource_type='platform', platform_plan_id='pro')
--
-- Run against the local simulation database:
--   docker exec -i blockhost-local-postgres psql -U blockhost -d blockhost \
--     < deploy/local/seed_local_pro.sql
--
-- >>> Change the email in the line below to your local account first. <<<
-- ============================================================================
\set user_email 'you@local.test'

-- 1. Bypass email verification so local login works without SMTP.
UPDATE users
SET email_verified_at = NOW(),
    email_verification_otp_hash = NULL,
    email_verification_expires_at = NULL
WHERE email = :'user_email';

-- 2. (Optional) promote the account to admin — handy for approving agent nodes.
UPDATE users SET is_admin = true WHERE email = :'user_email';

-- 3. Grant an active Pro subscription (idempotent: skipped if one is live).
--    Platform plans (hobby/pro/enterprise) are seeded by the app on startup;
--    this insert guarantees the rows exist even before first boot.
INSERT INTO platform_plans (id, tier, name, tagline, price_monthly, currency,
                            paddle_price_id, active, is_custom, sort_order,
                            features, entitlements, created_at, updated_at)
VALUES ('pro', 'pro', 'Pro',
        'Everything you need to build and scale your app.',
        20.00, 'USD', NULL, true, false, 1,
        '["All Hobby features", "Cold start prevention", "Custom domains"]',
        '{"max_apps": 25, "max_databases": 10, "max_ram_mb_per_app": 4096, "custom_domains": true,
           "auto_sleep_minutes": null, "included_bandwidth_gb": 1000, "included_compute_gb_hr": 2000,
           "monthly_credit_usd": 20.0, "bandwidth_overage_per_gb": 0.15, "compute_overage_per_gb_hr": 0.0125}',
        NOW(), NOW())
ON CONFLICT (id) DO NOTHING;

INSERT INTO subscriptions (id, user_id, server_id, resource_type, resource_id,
                           platform_plan_id, plan_id, starts_at, expires_at, status,
                           provider_subscription_id, provider, created_at, updated_at)
SELECT gen_random_uuid(), u.id, NULL, 'platform', NULL,
       'pro', NULL, NOW(), NOW() + INTERVAL '30 days', 'active',
       NULL, 'manual', NOW(), NOW()
FROM users u
WHERE u.email = :'user_email'
  AND NOT EXISTS (
    SELECT 1 FROM subscriptions s
    WHERE s.user_id = u.id AND s.resource_type = 'platform'
      AND s.status = 'active' AND s.expires_at > NOW()
  );

-- 4. Verify.
SELECT u.email,
       COALESCE(s.platform_plan_id, 'hobby (no subscription)') AS plan,
       s.status, s.provider, s.expires_at
FROM users u
LEFT JOIN subscriptions s
  ON s.user_id = u.id AND s.resource_type = 'platform'
WHERE u.email = :'user_email'
ORDER BY s.created_at DESC NULLS LAST;

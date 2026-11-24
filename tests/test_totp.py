import time


def test_totp_accepts_current_and_adjacent_window():
    from blockhost_backend.services.totp import totp_code, verify_totp

    secret = "JBSWY3DPEHPK3PXP"
    now = int(time.time())
    assert verify_totp(secret, totp_code(secret, timestamp=now), timestamp=now)
    assert verify_totp(secret, totp_code(secret, timestamp=now - 30), timestamp=now)
    assert not verify_totp(secret, "000000", timestamp=now)


def test_totp_rejects_malformed_input():
    from blockhost_backend.services.totp import verify_totp

    assert not verify_totp("bad!", "123456")
    assert not verify_totp("JBSWY3DPEHPK3PXP", "12345")

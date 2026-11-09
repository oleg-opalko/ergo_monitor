
from app.monitors.imou_api import calculate_sign


def test_calculate_sign_official_example():
    result = calculate_sign(
        timestamp=1706511734,
        nonce="f5a1ae2d-c09c-4d39-a744-83a5c2c653c2",
        app_secret="test123456789test123456789",
    )

    assert result == (
        "xjhCQBoJ9hRDsCjyDcHjtDNzRZ3ZJezcawsfWeiaoxU="
    )

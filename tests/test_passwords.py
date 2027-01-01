from backend.core.passwords import hash_password, verify_password


def test_correct_password():

    stored = hash_password("demo-password")

    assert stored.startswith("$argon2id$")
    assert len(stored) <= 255
    assert verify_password("demo-password", stored)


def test_wrong_password():

    stored = hash_password("demo-password")

    assert not verify_password("wrong-password", stored)


def test_invalid_hash():

    assert not verify_password("demo-password", "invalid-hash")


def test_random_salt():

    assert hash_password("demo-password") != hash_password("demo-password")
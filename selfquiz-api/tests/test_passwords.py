import pytest

from app.passwords import hash_password, password_problem, verify_password

VALID_PASSWORD = "salajane!1"


def test_correct_password_verifies():
    assert verify_password(hash_password(VALID_PASSWORD), VALID_PASSWORD)


def test_wrong_password_does_not_verify():
    assert not verify_password(hash_password(VALID_PASSWORD), "vale!parool")


def test_hash_is_not_the_password():
    assert hash_password(VALID_PASSWORD) != VALID_PASSWORD


@pytest.mark.parametrize(
    "password, problem",
    [
        ("lühi!1", "password_too_short"),
        ("pikkparool1", "password_needs_special"),
        ("pikk parool 1", "password_needs_special"),
        (VALID_PASSWORD, None),
    ],
)
def test_password_rules(password, problem):
    assert password_problem(password) == problem

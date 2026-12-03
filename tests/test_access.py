import pytest
from werkzeug.security import generate_password_hash

PASSWORD = "correct horse battery staple"


@pytest.fixture
def locked(app):
    """Turn the password gate on with a known password."""
    app.config.update(REQUIRE_PASSWORD=True, PASSWORD_HASH=generate_password_hash(PASSWORD))


def unlock(client, password=PASSWORD, next_url=""):
    """Submit the unlock form."""
    return client.post("/unlock", data={"password": password, "next": next_url})


@pytest.mark.parametrize("url", ["/", "/expenses", "/categories", "/expenses/new"])
def test_pages_ask_for_the_password(client, locked, url):
    """Verify that every page sends a locked visitor to the unlock page."""
    response = client.get(url)
    assert response.status_code == 302
    assert response.headers["Location"].startswith("/unlock?next=")


def test_static_files_stay_open(client, locked):
    """Verify that the stylesheet loads on the unlock page."""
    assert client.get("/static/styles.css").status_code == 200


def test_wrong_password_keeps_the_app_locked(client, locked):
    """Verify that a wrong password shows an error and unlocks nothing."""
    response = unlock(client, password="wrong")
    assert response.status_code == 400
    assert b"Wrong password." in response.data
    assert client.get("/").status_code == 302


def test_right_password_returns_to_the_page(client, locked):
    """Verify that the right password opens the page the visitor wanted."""
    response = unlock(client, next_url="/categories")
    assert response.headers["Location"] == "/categories"
    assert client.get("/").status_code == 200


def test_unlock_keeps_the_device_unlocked(client, locked):
    """Verify that the session cookie outlives the browser (it has an expiry date)."""
    response = unlock(client)
    assert "Expires=" in response.headers["Set-Cookie"]


@pytest.mark.parametrize("target", ["https://evil.example", "//evil.example", "/\\evil.example"])
def test_next_never_leaves_the_site(client, locked, target):
    """Verify that the redirect after unlocking ignores other sites."""
    response = unlock(client, next_url=target)
    assert response.headers["Location"] == "/"


def test_lock_forgets_the_password(client, locked):
    """Verify that Lock asks for the password again."""
    unlock(client)
    client.post("/lock")
    assert client.get("/").status_code == 302


def test_missing_hash_keeps_everything_locked(client, app):
    """Verify that without a configured password nothing can be unlocked."""
    app.config.update(REQUIRE_PASSWORD=True, PASSWORD_HASH=None)
    response = unlock(client, password="")
    assert response.status_code == 400
    assert b"Access is not set up yet" in response.data
    assert client.get("/").status_code == 302


def test_malformed_hash_shows_a_message(client, app):
    """Verify that a badly copied hash keeps the app locked without crashing."""
    app.config.update(REQUIRE_PASSWORD=True, PASSWORD_HASH="32768:8:1$salt$hash")
    response = unlock(client, password="anything")
    assert response.status_code == 400
    assert b"not a valid hash" in response.data
    assert client.get("/").status_code == 302

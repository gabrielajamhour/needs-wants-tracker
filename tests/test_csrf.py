import re

import pytest

TOKEN_FIELD = 'name="csrf_token"'
TOKEN_PATTERN = re.compile(r'name="csrf_token" value="([^"]+)"')


@pytest.fixture
def enable_csrf(app):
    """Turn CSRF protection on for the rest of the test (after any setup posts)."""

    def enable():
        """Require the CSRF token on every POST from now on."""
        app.config["WTF_CSRF_ENABLED"] = True

    return enable


@pytest.mark.parametrize("url", ["/expenses/new", "/expenses", "/categories", "/?edit=income"])
def test_every_post_form_has_a_token(client, add_expense, enable_csrf, url):
    """Verify that each POST form on a page carries the CSRF token."""
    add_expense()  # So /expenses shows a row with its delete form
    enable_csrf()
    page = client.get(url).data.decode()
    forms = page.count('method="post"')
    assert forms > 0
    assert page.count(TOKEN_FIELD) == forms


def test_post_without_token_is_rejected(client, enable_csrf, db_rows):
    """Verify that a POST without the token changes nothing and returns to the form."""
    enable_csrf()
    response = client.post(
        "/categories",
        data={"name": "streaming", "type": "wants"},
        headers={"Referer": "http://localhost/categories"},
    )
    assert response.status_code == 302
    assert response.headers["Location"] == "/categories"
    assert not db_rows("SELECT id FROM categories WHERE name = 'streaming'")
    assert b"This form expired." in client.get("/categories").data


def test_post_with_token_is_accepted(client, enable_csrf, db_rows):
    """Verify that a POST with the page's token works as before."""
    enable_csrf()
    token = TOKEN_PATTERN.search(client.get("/categories").data.decode()).group(1)
    response = client.post(
        "/categories", data={"name": "streaming", "type": "wants", "csrf_token": token}
    )
    assert response.status_code == 302
    assert db_rows("SELECT id FROM categories WHERE name = 'streaming'")


def test_rejected_post_never_redirects_to_another_site(client, enable_csrf):
    """Verify that the error page ignores a referrer from another site."""
    enable_csrf()
    response = client.post("/categories", headers={"Referer": "https://evil.example/categories"})
    assert response.status_code == 302
    assert response.headers["Location"] == "/"

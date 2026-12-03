"""Show/Hide password button (NIST SP 800-63B), kept CSP-safe."""


def test_password_boxes_get_a_show_button_without_weakening_the_csp(client):
    """Usability (NIST SP 800-63B: let people view the password they type) without unsafe
    JavaScript: the button comes from a separate file the CSP allows, never inline script."""
    import os
    import re
    page = client.get("/login")
    html = page.get_data(as_text=True)
    assert '<script src="/static/show-password.js" defer></script>' in html
    csp = page.headers["Content-Security-Policy"]
    assert "default-src 'self'" in csp and "unsafe-inline" not in csp
    script = client.get("/static/show-password.js")
    assert script.status_code == 200 and "javascript" in script.content_type
    assert 'button.type = "button"' in script.get_data(as_text=True)   # never submits the form
    folder = os.path.join(os.path.dirname(__file__), "..", "templates")
    for name in os.listdir(folder):                                     # no inline <script> anywhere
        with open(os.path.join(folder, name), encoding="utf-8") as template:
            code = re.sub(r"\{#.*?#\}", "", template.read(), flags=re.S)   # ignore Jinja comments
            assert not re.search(r"<script(?![^>]*\bsrc=)", code), name

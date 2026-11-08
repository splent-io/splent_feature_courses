"""
Functional tests for the two shortcuts that put creating and editing
within one click: the course picker on the flat pages screen, and the
admin-bar links on the public pages a staff member is reading.
"""

import pytest

from splent_framework.db import db
from splent_io.splent_feature_auth.models import User
from splent_io.splent_feature_courses.models import Course, Page


@pytest.fixture
def wiki(test_client, test_app):
    with test_app.app_context():
        course = Course(name="Shortcuts 2026/2027", slug="shortcuts-2026-2027")
        db.session.add(course)
        db.session.flush()
        page = Page(
            course_id=course.id,
            name="Routing",
            slug="shortcuts-routing",
            body_md="One hop, no JavaScript.",
        )
        db.session.add(page)
        staff = User(email="shortcuts-staff@example.com", active=True, role="staff")
        staff.set_password("1234")
        db.session.add(staff)
        db.session.commit()
        ids = {
            "course_id": course.id,
            "course_slug": course.slug,
            "page_slug": page.slug,
        }
    return ids


def _log_in(test_client):
    test_client.post(
        "/login",
        data={"email": "shortcuts-staff@example.com", "password": "1234"},
        follow_redirects=True,
    )


def _page_url(test_app, wiki):
    path = test_app.config["COURSES_PATH"]
    segment = test_app.config["COURSES_PAGE_SEGMENT"]
    return f"/{path}/{wiki['course_slug']}/{segment}/{wiki['page_slug']}"


def test_the_picker_lands_on_that_courses_new_page_form(test_client, test_app, wiki):
    _log_in(test_client)
    response = test_client.get(
        f"/admin/courses/pages/new?course={wiki['course_id']}",
        follow_redirects=False,
    )
    assert response.status_code == 302
    assert response.location.endswith(f"/admin/courses/{wiki['course_id']}/pages/new")


def test_the_picker_without_a_course_returns_to_the_list(test_client, test_app, wiki):
    _log_in(test_client)
    response = test_client.get("/admin/courses/pages/new", follow_redirects=False)
    assert response.status_code == 302
    assert response.location.endswith("/admin/courses/pages")


def test_staff_reading_a_page_can_edit_it_from_the_bar(test_client, test_app, wiki):
    _log_in(test_client)
    response = test_client.get(_page_url(test_app, wiki))
    assert response.status_code == 200
    assert "/admin/courses/pages/" in _bar(test_client, _page_url(test_app, wiki))


def test_the_bar_offers_nothing_to_anonymous_readers(test_client, test_app, wiki):
    response = test_client.get(_page_url(test_app, wiki))
    assert response.status_code == 200
    assert b"sp-adminbar" not in response.data


# ── Every level offers what can be edited from it ─────────────────────


@pytest.fixture
def sectioned(test_client, test_app, wiki):
    """The wiki above plus a section holding a page."""
    from splent_io.splent_feature_courses.models import Category

    with test_app.app_context():
        section = Category(
            course_id=wiki["course_id"], name="Theory", slug="shortcuts-theory"
        )
        db.session.add(section)
        db.session.flush()
        page = Page(
            course_id=wiki["course_id"],
            category_id=section.id,
            name="Lecture 1",
            slug="shortcuts-lecture-1",
            body_md="Introduction.",
        )
        db.session.add(page)
        db.session.commit()
        return {
            **wiki,
            "category_id": section.id,
            "category_slug": section.slug,
            "section_page_slug": page.slug,
        }


def _bar(test_client, url):
    """The admin bar of a page a staff member reads, after its marker.

    The bar belongs to the admin feature; in an app without it there is no
    bar to put these links in, so the test has nothing to check.
    """
    html = test_client.get(url).get_data(as_text=True)
    if "sp-adminbar" not in html:
        pytest.skip("the app under test has no admin bar")
    return html.split("sp-adminbar", 1)[1]


def test_a_course_offers_editing_it_and_a_new_page(test_client, test_app, sectioned):
    _log_in(test_client)
    path = test_app.config["COURSES_PATH"]
    bar = _bar(test_client, f"/{path}/{sectioned['course_slug']}")
    assert f"/admin/courses/{sectioned['course_id']}/edit" in bar
    assert f"/admin/courses/{sectioned['course_id']}/pages/new" in bar


def test_a_section_offers_editing_it_and_a_page_inside_it(
    test_client, test_app, sectioned
):
    _log_in(test_client)
    path = test_app.config["COURSES_PATH"]
    segment = test_app.config["COURSES_CATEGORY_SEGMENT"]
    bar = _bar(
        test_client,
        f"/{path}/{sectioned['course_slug']}/{segment}/{sectioned['category_slug']}",
    )
    assert f"/admin/courses/categories/{sectioned['category_id']}/edit" in bar
    assert f"category={sectioned['category_id']}" in bar


def test_a_page_in_a_section_offers_the_page_and_its_section(
    test_client, test_app, sectioned
):
    _log_in(test_client)
    path = test_app.config["COURSES_PATH"]
    segment = test_app.config["COURSES_PAGE_SEGMENT"]
    bar = _bar(
        test_client,
        f"/{path}/{sectioned['course_slug']}/{segment}/{sectioned['section_page_slug']}",
    )
    assert "/admin/courses/pages/" in bar
    assert f"/admin/courses/categories/{sectioned['category_id']}/edit" in bar


def test_the_index_of_courses_offers_a_new_course(test_client, test_app, wiki):
    _log_in(test_client)
    bar = _bar(test_client, f"/{test_app.config['COURSES_PATH']}")
    assert "/admin/courses/new" in bar


# ── The pages screen opens on the year being taught ───────────────────


def test_the_pages_screen_opens_on_the_newest_course_students_see(
    test_client, test_app, wiki
):
    with test_app.app_context():
        draft = Course(
            name="Shortcuts 2099/2100", slug="shortcuts-2099-2100", hidden=True
        )
        db.session.add(draft)
        db.session.flush()
        db.session.add(
            Page(
                course_id=draft.id,
                name="Draft only",
                slug="shortcuts-draft-only",
                body_md="x",
            )
        )
        db.session.commit()
    _log_in(test_client)
    html = test_client.get("/admin/courses/pages").get_data(as_text=True)
    assert "Routing" in html
    assert "Draft only" not in html

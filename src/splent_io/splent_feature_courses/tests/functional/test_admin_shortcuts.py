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
    assert b"/admin/courses/pages/" in response.data


def test_the_bar_offers_nothing_to_anonymous_readers(test_client, test_app, wiki):
    response = test_client.get(_page_url(test_app, wiki))
    assert response.status_code == 200
    assert b"sp-adminbar" not in response.data

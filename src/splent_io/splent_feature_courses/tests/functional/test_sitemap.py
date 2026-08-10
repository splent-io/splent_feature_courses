"""
Functional tests for the sitemap, which is the visibility contract as
crawlers read it.

A sitemap is the one file a crawler trusts wholesale and caches for days,
so a withheld page named in it is a worse leak than a stray link: the URL
is handed to every search engine with a request to come and index it. The
contract is the same one the public screens keep, byte for byte in the
other direction: nothing may appear here that would answer 404 to the
anonymous visitor who follows it, and a released page must appear, or the
material nobody links to is material nobody finds.

The entries are asserted through the XML rather than by substring: a page
URL contains its course's URL as a prefix, and a substring check would
pass for the wrong reason.
"""

import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

import pytest

from splent_framework.db import db
from splent_io.splent_feature_auth.models import User
from splent_io.splent_feature_courses.models import Category, Course, Page

NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"


def _path(test_app, *parts) -> str:
    path = test_app.config["COURSES_PATH"]
    return "/".join([f"/{path}", *parts])


def _page_path(test_app, course_slug, page_slug) -> str:
    return _path(
        test_app, course_slug, test_app.config["COURSES_PAGE_SEGMENT"], page_slug
    )


def _category_path(test_app, course_slug, category_slug) -> str:
    return _path(
        test_app,
        course_slug,
        test_app.config["COURSES_CATEGORY_SEGMENT"],
        category_slug,
    )


def _entries(response) -> dict:
    """The sitemap as {path: lastmod or None}, parsed rather than grepped."""
    root = ET.fromstring(response.data)
    entries = {}
    for url in root.iter(f"{NS}url"):
        loc = urlparse(url.find(f"{NS}loc").text).path
        lastmod = url.find(f"{NS}lastmod")
        entries[loc] = lastmod.text if lastmod is not None else None
    return entries


@pytest.fixture
def wiki(test_client, test_app):
    """A released course with a released page and a second page to withhold.

    Takes test_client so the database reset happens before this data is
    created, and closes the app context before yielding: Flask reuses an
    already pushed context for test client requests, and one held open
    would serve them from this session's identity map.
    """
    with test_app.app_context():
        course = Course(name="Subject 2026/2027", slug="sitemap-2026-2027")
        db.session.add(course)
        db.session.flush()
        category = Category(
            course_id=course.id, name="Practicals", slug="practicals", position=0
        )
        db.session.add(category)
        db.session.flush()
        released = Page(
            course_id=course.id,
            category_id=category.id,
            name="Lab 1",
            slug="sitemap-lab-1",
            body_md="Bring a laptop.",
        )
        withheld = Page(
            course_id=course.id,
            category_id=category.id,
            name="Lab 2",
            slug="sitemap-lab-2",
            body_md="Exam material.",
        )
        db.session.add_all([released, withheld])

        staff = User(email="sitemap-staff@example.com", active=True, role="staff")
        staff.set_password("1234")
        db.session.add(staff)
        db.session.commit()

        ids = {
            "course_id": course.id,
            "course_slug": course.slug,
            "category_id": category.id,
            "released_id": released.id,
            "released_slug": released.slug,
            "withheld_id": withheld.id,
            "withheld_slug": withheld.slug,
        }

    return ids


def _withhold(test_app, model, item_id, **fields):
    with test_app.app_context():
        item = db.session.get(model, item_id)
        for key, value in fields.items():
            setattr(item, key, value)
        db.session.commit()


def test_the_sitemap_is_xml_and_lists_what_a_reader_can_open(
    test_client, test_app, wiki
):
    response = test_client.get("/sitemap.xml")

    assert response.status_code == 200
    assert response.content_type.startswith("application/xml")

    entries = _entries(response)
    assert _path(test_app) in entries
    assert _path(test_app, wiki["course_slug"]) in entries
    assert _category_path(test_app, wiki["course_slug"], "practicals") in entries
    assert _page_path(test_app, wiki["course_slug"], wiki["released_slug"]) in entries


def test_a_hidden_page_is_absent_while_a_released_one_is_listed(
    test_client, test_app, wiki
):
    """The discrimination itself: same course, same section, one flag."""
    _withhold(test_app, Page, wiki["withheld_id"], hidden=True)

    entries = _entries(test_client.get("/sitemap.xml"))

    assert _page_path(test_app, wiki["course_slug"], wiki["released_slug"]) in entries
    assert (
        _page_path(test_app, wiki["course_slug"], wiki["withheld_slug"]) not in entries
    )


def test_a_page_scheduled_for_later_is_absent_until_its_moment(
    test_client, test_app, wiki
):
    later = datetime.now(timezone.utc) + timedelta(days=2)
    _withhold(test_app, Page, wiki["withheld_id"], publish_at=later)

    entries = _entries(test_client.get("/sitemap.xml"))
    assert (
        _page_path(test_app, wiki["course_slug"], wiki["withheld_slug"]) not in entries
    )


def test_a_page_whose_moment_has_passed_is_listed(test_client, test_app, wiki):
    earlier = datetime.now(timezone.utc) - timedelta(minutes=1)
    _withhold(test_app, Page, wiki["withheld_id"], publish_at=earlier)

    entries = _entries(test_client.get("/sitemap.xml"))
    assert _page_path(test_app, wiki["course_slug"], wiki["withheld_slug"]) in entries


def test_a_withheld_category_keeps_its_released_pages_out(
    test_client, test_app, wiki
):
    """Sensitive material is scheduled on the branch, not leaf by leaf."""
    _withhold(test_app, Category, wiki["category_id"], hidden=True)

    entries = _entries(test_client.get("/sitemap.xml"))

    assert _path(test_app, wiki["course_slug"]) in entries
    assert _category_path(test_app, wiki["course_slug"], "practicals") not in entries
    assert (
        _page_path(test_app, wiki["course_slug"], wiki["released_slug"]) not in entries
    )


def test_a_hidden_course_disappears_with_everything_in_it(
    test_client, test_app, wiki
):
    _withhold(test_app, Course, wiki["course_id"], hidden=True)

    entries = _entries(test_client.get("/sitemap.xml"))

    assert _path(test_app) in entries
    assert _path(test_app, wiki["course_slug"]) not in entries
    assert (
        _page_path(test_app, wiki["course_slug"], wiki["released_slug"]) not in entries
    )


def test_a_staff_cookie_does_not_widen_the_sitemap(test_client, test_app, wiki):
    """The sitemap is for machines and shows the anonymous view to everyone.

    Staff read withheld pages on the site itself; a sitemap fetched with a
    staff session must not name them, because the file does not stay with
    the person who fetched it.
    """
    _withhold(test_app, Page, wiki["withheld_id"], hidden=True)

    anonymous = _entries(test_client.get("/sitemap.xml"))
    test_client.post(
        "/login",
        data={"email": "sitemap-staff@example.com", "password": "1234"},
        follow_redirects=True,
    )
    as_staff = _entries(test_client.get("/sitemap.xml"))

    assert as_staff == anonymous
    assert (
        _page_path(test_app, wiki["course_slug"], wiki["withheld_slug"])
        not in as_staff
    )


def test_lastmod_comes_from_the_page_updated_at(test_client, test_app, wiki):
    with test_app.app_context():
        page = db.session.get(Page, wiki["released_id"])
        expected = page.updated_at.date().isoformat()

    entries = _entries(test_client.get("/sitemap.xml"))
    assert (
        entries[_page_path(test_app, wiki["course_slug"], wiki["released_slug"])]
        == expected
    )

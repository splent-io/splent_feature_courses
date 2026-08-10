"""
Functional tests for the description tag the public screens hand the shell.

A search result shows a title and a description, and until now the
description was the site's tagline on every page, which tells a student
searching for last week's lab nothing. Each public screen now passes the
shell an excerpt of its own material, stripped of markup: a page describes
itself with its opening prose, a course and its sections with the course's
description.

Asserted against the rendered head, because the contract is with the
shell: whatever the view computes only matters once public_base has put it
inside the meta tag.
"""

import pytest

from splent_framework.db import db
from splent_io.splent_feature_courses.models import Category, Course, Page
from splent_io.splent_feature_courses.services import meta_description


def _path(test_app, *parts) -> str:
    path = test_app.config["COURSES_PATH"]
    return "/".join([f"/{path}", *parts])


@pytest.fixture
def material(test_client, test_app):
    """A released course with a described page, context closed before use."""
    with test_app.app_context():
        course = Course(
            name="Subject 2026/2027",
            slug="seo-2026-2027",
            description="Everything the subject publishes, week by week.",
        )
        db.session.add(course)
        db.session.flush()
        category = Category(
            course_id=course.id, name="Practicals", slug="practicals", position=0
        )
        db.session.add(category)
        db.session.flush()
        page = Page(
            course_id=course.id,
            category_id=category.id,
            name="Lab 1",
            slug="seo-lab-1",
            body_md="# Lab 1\n\nBring a **laptop** and the `vagrant` box.",
        )
        db.session.add(page)
        db.session.commit()

        ids = {
            "course_slug": course.slug,
            "category_slug": category.slug,
            "page_slug": page.slug,
        }

    return ids


def test_a_page_describes_itself_with_its_own_prose(test_client, test_app, material):
    response = test_client.get(
        _path(
            test_app,
            material["course_slug"],
            test_app.config["COURSES_PAGE_SEGMENT"],
            material["page_slug"],
        )
    )

    assert response.status_code == 200
    # Markup stripped: the heading text and the words survive, the hashes,
    # asterisks and backticks do not.
    assert (
        b'name="description" content="Lab 1 Bring a laptop and the vagrant box."'
        in response.data
    )


def test_a_course_describes_itself_with_its_description(
    test_client, test_app, material
):
    response = test_client.get(_path(test_app, material["course_slug"]))

    assert response.status_code == 200
    assert (
        b'name="description" '
        b'content="Everything the subject publishes, week by week."'
    ) in response.data


def test_a_category_borrows_the_course_description(test_client, test_app, material):
    response = test_client.get(
        _path(
            test_app,
            material["course_slug"],
            test_app.config["COURSES_CATEGORY_SEGMENT"],
            material["category_slug"],
        )
    )

    assert response.status_code == 200
    assert (
        b'name="description" '
        b'content="Everything the subject publishes, week by week."'
    ) in response.data


def test_the_excerpt_is_cut_at_a_word_and_sized_for_the_tag():
    """The helper itself, at the edge the tag is for."""
    long_body = "word " * 100
    excerpt = meta_description(long_body)

    assert len(excerpt) <= 161
    assert excerpt.endswith("…")
    assert " wor…" not in excerpt

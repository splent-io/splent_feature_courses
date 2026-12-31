"""What this feature answers by looking at the request being served."""

from __future__ import annotations

from flask import current_app, has_request_context, request

from splent_io.splent_feature_courses.services import CoursesService


def search_current_scope() -> str | None:
    """The course the reader is looking at, or nothing.

    Read here rather than by a search feature, which does not know that
    /cursos/<slug> means a course and must never learn it: these URLs are
    this feature's, built from its own configuration, and free to change
    without anything else noticing.
    """
    if not has_request_context():
        return None
    path = (current_app.config.get("COURSES_PATH") or "").strip("/")
    if not path:
        return None
    parts = [part for part in request.path.split("/") if part]
    if len(parts) < 2 or parts[0] != path:
        return None
    slug = parts[1]
    return slug if CoursesService().course_by_slug(slug) is not None else None

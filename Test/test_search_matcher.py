"""Authored matching and ordering expectations over fictional authorized records."""

from copy import deepcopy
from dataclasses import replace
from datetime import date, datetime
import unicodedata
import unittest
from unittest.mock import patch
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from WebServer.Searcher.academic_search import SearchFilterError, SearchSnapshot, map_task, search_records
from test_search_records import task


import pytest
pytestmark = pytest.mark.search_core

IDS = {
    1: "11111111-1111-4111-8111-111111111111",
    2: "22222222-2222-4222-8222-222222222222",
    3: "33333333-3333-4333-8333-333333333333",
    4: "44444444-4444-4444-8444-444444444444",
    5: "55555555-5555-4555-8555-555555555555",
    6: "66666666-6666-4666-8666-666666666666",
}


def key(number, scope="public"):
    return scope, IDS[number]


def record(number, *, scope="public", **fields):
    return map_task(task(id=IDS[number], **fields), scope=scope)


def keys(records):
    return [record.key for record in records]


def event_record(number, **fields):
    points = fields.get("training_points")
    persisted_points = points if points is not None and 0 <= points <= 24 else 0
    mapped = record(number, **{**fields, "type": "event", "estimated_hours": 2,
                              "training_points": persisted_points,
                              "training_point_category": "Articles 3" if persisted_points else None})
    return replace(mapped, training_points=points)


def comparison_records():
    return (
        event_record(1, title="Thiện nguyện", training_points=0),
        event_record(2, title="Thiện nguyện", training_points=4),
        event_record(1, scope="personal", title="Thiện nguyện", training_points=5),
        event_record(4, title="Thiện nguyện", training_points=7),
        event_record(5, scope="personal", title="Thiện nguyện", training_points=None),
        record(3, type="class", title="Thiện nguyện", training_points=5),
        record(2, scope="personal", type="assignment", title="Thiện nguyện", training_points=7),
        record(5, title="Thiện nguyện", training_points=4),
        record(6, scope="personal", type="personal", title="Thiện nguyện", training_points=0),
    )


class SearchMatcherTests(unittest.TestCase):
    def test_every_point_comparison_phrase_unit_topic_and_normalization(self):
        zero, four, five, seven = key(1), key(2), key(1, "personal"), key(4)
        comparisons = (
            (("5 {unit}", "bằng 5 {unit}"),
             {"min_training_points": 5, "max_training_points": 5}, [five], [five]),
            (("hơn 5 {unit}", "lớn hơn 5 {unit}", "nhiều hơn 5 {unit}", "trên 5 {unit}"),
             {"min_training_points": 6}, [seven], [seven]),
            (("ít hơn 5 {unit}", "nhỏ hơn 5 {unit}", "bé hơn 5 {unit}", "dưới 5 {unit}"),
             {"max_training_points": 4}, [zero, four], [zero, four]),
            (("từ 5 {unit}", "ít nhất 5 {unit}", "tối thiểu 5 {unit}", "5 {unit} trở lên"),
             {"min_training_points": 5}, [five, seven], [five, seven]),
            (("nhiều nhất 5 {unit}", "tối đa 5 {unit}", "5 {unit} trở xuống"),
             {"max_training_points": 5}, [zero, four, five], [five, zero, four]),
        )
        records = comparison_records()
        for phrases, bounds, eligible, hits in comparisons:
            for phrase in phrases:
                for unit in ("điểm", "điểm rèn luyện", "ĐRL"):
                    for topic in ("", "thiện nguyện"):
                        query = f"{topic} {phrase.format(unit=unit)}".strip()
                        for variant in (query, query.upper(), unicodedata.normalize("NFD", query),
                                        " \t" + "\t \n".join(query.split()) + "\n "):
                            with self.subTest(query=variant):
                                result = search_records(records, variant)
                                self.assertEqual(result.topic, topic.upper() if variant == query.upper() else topic)
                                self.assertEqual(keys(result.eligible_records), eligible)
                                self.assertEqual(keys(result.hits), hits)
                                self.assertEqual(dict(result.effective_filters), {
                                    "types": ("event",), **bounds,
                                })

    def test_comparisons_filter_nonliteral_candidates_and_preserve_event_inference(self):
        records = (event_record(1, title="Unrelated", training_points=4),
                   event_record(2, title="Thiện nguyện", training_points=4),
                   event_record(3, title="Thiện nguyện", training_points=5))
        result = search_records(records, "thiện nguyện ít hơn 5 điểm")
        self.assertEqual(result.topic, "thiện nguyện")
        self.assertEqual(keys(result.eligible_records), [key(1), key(2)])
        self.assertEqual(keys(result.hits), [key(2)])
        event = record(4, type="event", title="Thiện nguyện", training_points=5,
                       training_point_category="Articles 3", estimated_hours=2)
        result = search_records((*records, event), "sự kiện thiện nguyện dưới 6 ĐRL",
                                filters={"types": ["event", "assignment"]})
        self.assertEqual(result.topic, "thiện nguyện")
        self.assertEqual(result.effective_filters["types"], ("event",))
        self.assertEqual(keys(result.eligible_records), [key(1), key(2), key(3), key(4)])
        self.assertEqual(keys(result.hits), [key(2), key(3), key(4)])
        for kind in ("class", "assignment", "announcement", "personal"):
            with self.subTest(kind=kind):
                selected = {"types": [kind]}
                result = search_records(comparison_records(), "sự kiện hơn 4 điểm", filters=selected)
                self.assertEqual(result.effective_filters["types"], ())
                self.assertEqual(result.eligible_records, ())
                self.assertEqual(result.hits, ())
                self.assertEqual(selected, {"types": [kind]})

    def test_strict_and_inclusive_intersections_with_selected_bounds(self):
        zero, four, five, seven = key(1), key(2), key(1, "personal"), key(4)
        records = comparison_records()
        for query, selected, effective, eligible, hits in (
            ("hơn 4 điểm", {"max_training_points": 5},
             {"min_training_points": 5, "max_training_points": 5}, [five], [five]),
            ("ít hơn 5 điểm", {"min_training_points": 4},
             {"min_training_points": 4, "max_training_points": 4}, [four], [four]),
            ("từ 5 điểm", {"max_training_points": 5},
             {"min_training_points": 5, "max_training_points": 5}, [five], [five]),
            ("tối đa 5 điểm", {"min_training_points": 5},
             {"min_training_points": 5, "max_training_points": 5}, [five], [five]),
            ("5 điểm trở lên", {"min_training_points": 7},
             {"min_training_points": 7}, [seven], [seven]),
            ("5 điểm trở xuống", {"max_training_points": 4},
             {"max_training_points": 4}, [zero, four], [zero, four]),
            ("hơn 5 điểm", {"min_training_points": 5},
             {"min_training_points": 6}, [seven], [seven]),
            ("ít hơn 5 điểm", {"max_training_points": 5},
             {"max_training_points": 4}, [zero, four], [zero, four]),
        ):
            with self.subTest(query=query, selected=selected):
                original = deepcopy(selected)
                result = search_records(records, query, filters=selected)
                self.assertEqual(keys(result.eligible_records), eligible)
                self.assertEqual(keys(result.hits), hits)
                self.assertEqual(dict(result.effective_filters), {
                    "types": ("event",), **effective,
                })
                self.assertEqual(selected, original)
        for query, selected in (
            ("hơn 5 điểm", {"max_training_points": 5}),
            ("nhiều hơn 5 điểm", {"max_training_points": 5}),
            ("ít hơn 5 điểm", {"min_training_points": 5}),
            ("bé hơn 5 điểm", {"min_training_points": 5}),
            ("tối đa 5 điểm", {"min_training_points": 7}),
        ):
            with self.subTest(query=query), self.assertRaisesRegex(SearchFilterError, "Conflicting"):
                search_records(records, query, filters=selected)

    def test_point_domain_edges_are_not_clamped_and_unknown_points_never_qualify(self):
        records = (*comparison_records(), event_record(6, title="Thiện nguyện", training_points=100))
        zero, four, five, seven, hundred = key(1), key(2), key(1, "personal"), key(4), key(6)
        for query, expected in (
            ("ít hơn 1 điểm", [zero]), ("tối đa 0 điểm", [zero]), ("0 điểm", [zero]),
            ("hơn 0 điểm", [five, four, seven, hundred]),
            ("từ 0 điểm", [five, zero, four, seven, hundred]),
            ("tối đa 100 điểm", [five, zero, four, seven, hundred]),
            ("ít hơn 100 điểm", [five, zero, four, seven]),
            ("hơn 99 điểm", [hundred]), ("từ 100 điểm", [hundred]),
            ("100 điểm", [hundred]), ("bằng 000005 ĐRL", [five]),
        ):
            with self.subTest(query=query):
                result = search_records(records, query)
                self.assertEqual(keys(result.hits), expected)
                self.assertNotIn(key(5, "personal"), keys(result.eligible_records))
        for query in ("ít hơn 0 điểm", "bé hơn 0 điểm", "hơn 100 điểm", "nhiều hơn 100 điểm"):
            with self.subTest(query=query), self.assertRaisesRegex(SearchFilterError, "Conflicting"):
                search_records(records, query)

    def test_exact_minimum_points_topic_and_effective_filters(self):
        records = tuple(event_record(n, title="Thiện nguyện", training_points=points)
                        for n, points in ((1, 4), (2, 5), (3, 7), (4, None)))
        for query, expected, bounds, topic in (
            ("5 điểm", [key(2)], {"min_training_points": 5, "max_training_points": 5}, ""),
            ("thiện nguyện 5 điểm", [key(2)], {"min_training_points": 5, "max_training_points": 5}, "thiện nguyện"),
            ("từ 5 điểm", [key(2), key(3)], {"min_training_points": 5}, ""),
            ("thiện nguyện từ 5 điểm", [key(2), key(3)], {"min_training_points": 5}, "thiện nguyện"),
        ):
            with self.subTest(query=query):
                result = search_records(records, query)
                self.assertEqual(keys(result.hits), expected)
                self.assertEqual(keys(result.eligible_records), expected)
                self.assertEqual(dict(result.effective_filters), {
                    "types": ("event",), **bounds,
                })
                self.assertEqual(result.topic, topic)

    def test_zero_and_unknown_are_distinct(self):
        records = (event_record(1, training_points=0), event_record(2, training_points=None))
        self.assertEqual(keys(search_records(records).hits), [key(1), key(2)])
        self.assertEqual(keys(search_records(records, "0 điểm").hits), [key(1)])
        self.assertEqual(keys(search_records(records, filters={"max_training_points": 0}).hits), [key(1)])
        self.assertEqual(keys(search_records(records, "từ 0 điểm").hits), [key(1)])

    def test_description_cross_field_case_accents_and_punctuation(self):
        records = (
            record(1, title="Bản tin", description="THIỆN NGUYỆN"),
            record(2, title="Thiện đầu tuần", description="nguyện"),
            record(3, title="Thien nguyen"),
            record(4, title="50%_! O'Reilly", description="\\ ' OR 1=1 --"),
        )
        self.assertEqual(keys(search_records(records, "  THIỆN\tnguyện\n").hits), [key(1), key(2)])
        self.assertEqual(keys(search_records(records, "thien nguyen").hits), [key(3)])
        self.assertEqual(keys(search_records(records, "50%_! O'Reilly \\ ' OR 1=1 --").hits), [key(4)])
        self.assertEqual(search_records(records, "quantum pineapple").hits, ())
        self.assertEqual(search_records(records, "%wildcard").hits, ())

    def test_exact_course_only_and_exact_title_priority(self):
        records = (
            record(1, title="Các bài tập", course="CSC10004"),
            record(2, title="CSC10004 thông báo"),
            record(3, title="Thông báo", description="CSC10004"),
            record(4, title="CSC10004"),
        )
        self.assertEqual(keys(search_records(records, "csc10004").hits), [key(1), key(4), key(2), key(3)])
        self.assertEqual(keys(search_records(records, "csc100").hits), [key(2), key(4), key(3)])

    def test_all_sorts_keep_matching_keys_and_full_scope_ties(self):
        records = (
            record(4, title="Topic extra", description=None),
            record(3, title="Topic", deadline="2026-11-25T08:00:00+07:00"),
            record(2, title="Topic extra", deadline="2026-11-24T08:00:00+07:00"),
            record(1, title="Topic extra", scope="public", deadline="2026-11-24T08:00:00+07:00"),
            record(1, title="TOPIC extra", scope="personal", deadline="2026-11-24T01:00:00Z"),
            record(5, title="Other", description="topic"),
            record(6, title="Unmatched candidate"),
        )
        snapshot = SearchSnapshot(records, ("public", "personal"), 100)
        expected = {
            "best_match": [key(3), key(1, "personal"), key(1), key(2), key(4), key(5)],
            "soonest_deadline": [key(1, "personal"), key(1), key(2), key(3), key(4), key(5)],
            "latest_deadline": [key(3), key(1, "personal"), key(1), key(2), key(4), key(5)],
            "title": [key(5), key(3), key(1, "personal"), key(1), key(2), key(4)],
        }
        with patch("WebServer.Searcher.academic_search.loader.load_snapshot", side_effect=AssertionError("Unexpected fetch")):
            for sort, ordered in expected.items():
                with self.subTest(sort=sort):
                    result = search_records(snapshot.records, "topic", sort=sort)
                    self.assertEqual(keys(result.hits), ordered)
                    self.assertEqual(set(keys(result.hits)), set(expected["best_match"]))
                    self.assertEqual(result.eligible_records, records)
                    self.assertIn(key(6), keys(result.eligible_records))
                    self.assertNotIn(key(6), keys(result.hits))
        self.assertIs(snapshot.records, records)
        self.assertEqual(keys(search_records(records, "topic").hits), expected["best_match"])
        self.assertEqual(search_records(records).sort, "soonest_deadline")
        self.assertEqual(keys(search_records(records).hits),
                         [key(1, "personal"), key(1), key(2), key(3), key(4), key(5), key(6)])

    def test_combined_filters_for_blank_and_point_only_queries(self):
        records = (
            record(1, type="assignment", course="CSC10004", training_points=5,
                   deadline="2026-11-23T17:30:00Z"),
            record(2, type="assignment", course="CSC10004", training_points=7,
                   deadline="2026-11-25T23:59:59+07:00"),
            record(3, type="class", course="CSC10004", training_points=5),
            record(4, type="assignment", course="CSC10005", training_points=5),
            record(5, type="assignment", course="CSC10004", training_points=None),
        )
        filters = {"types": ["assignment"], "course": "csc10004", "min_training_points": 5,
                   "max_training_points": 7, "deadline_start": "2026-11-24",
                   "deadline_end": date(2026, 11, 25)}
        before = deepcopy(filters)
        for query in ("", " \t\n"):
            with self.subTest(query=query):
                result = search_records(records, query, filters=filters)
                self.assertEqual(keys(result.hits), [key(1), key(2)])
                self.assertEqual(result.sort, "soonest_deadline")
                self.assertEqual(result.effective_filters["deadline_start"], date(2026, 11, 24))
        self.assertEqual(filters, before)
        for query in ("5 điểm", "từ 5 điểm"):
            result = search_records(records, query, filters=filters)
            self.assertEqual(result.hits, ())
            self.assertEqual(result.effective_filters["types"], ())
        self.assertEqual(search_records(records, filters={"course": "CSC1000"}).hits, ())

    def test_inclusive_local_dates_single_bounds_and_undated(self):
        records = (
            record(1, deadline="2026-11-23T16:59:59Z"),
            record(2, deadline="2026-11-23T17:00:00Z"),
            record(3, deadline="2026-11-24T16:59:59.999999Z"),
            record(4, deadline="2026-11-24T17:00:00Z"),
            record(5),
        )
        for filters, expected in (
            ({}, [key(1), key(2), key(3), key(4), key(5)]),
            ({"deadline_start": "2026-11-24", "deadline_end": "2026-11-24"}, [key(2), key(3)]),
            ({"deadline_start": "2026-11-24"}, [key(2), key(3), key(4)]),
            ({"deadline_end": "2026-11-24"}, [key(1), key(2), key(3)]),
        ):
            with self.subTest(filters=filters):
                self.assertEqual(keys(search_records(records, filters=filters).hits), expected)

    def test_historical_point_aliases_intersections_and_type_inference(self):
        event = record(1, type="event", title="Thiện nguyện", training_points=5,
                       training_point_category="Articles 3", estimated_hours=2)
        records = (event, event_record(2, title="Thiện nguyện", training_points=7))
        for query in ("5 điểm rèn luyện", "5 đrl", "000005 điểm",
                      unicodedata.normalize("NFD", "  TỪ 5 ĐIỂM RÈN LUYỆN SỰ KIỆN Thiện nguyện")):
            with self.subTest(query=query):
                result = search_records(records, query, filters={"max_training_points": 6})
                self.assertEqual(keys(result.hits), [key(1)])
        result = search_records(records, "sự kiện 5 điểm", filters={"types": ["event", "class"]})
        self.assertEqual(result.effective_filters["types"], ("event",))
        self.assertEqual(result.topic, "")
        result = search_records(records, "từ 5 điểm", filters={"min_training_points": 7})
        self.assertEqual(keys(result.hits), [key(2)])
        self.assertEqual(result.effective_filters["min_training_points"], 7)

    def test_conflicts_unsupported_grammar_and_invalid_inputs(self):
        for query in (
            "không phải 5 điểm", "không có 5 điểm", "3-5 điểm", "2.5 điểm", "2,5 điểm",
            "-5 điểm", "+5 điểm", ">= 5 điểm", "từ 3 đến 5 điểm", "5 điểm 5 đrl", "101 điểm",
            "không hơn 5 điểm", "chẳng dưới 5 điểm", "chưa tối đa 5 điểm", "hơn -5 điểm",
            "ít hơn 2.5 điểm", "tối đa +5 ĐRL", "5 điểm trở xuống 7 điểm", "từ 3–5 điểm",
            "hơn 5 điểm trở lên", "từ 5 điểm trở xuống", "từ hơn 5 điểm", "5 điểm đến 7",
        ):
            with self.subTest(query=query), self.assertRaises(SearchFilterError):
                search_records((), query)
        for query, filters in (
            ("5 điểm", {"min_training_points": 7}),
            ("từ 5 điểm", {"max_training_points": 3}),
            ("", {"deadline_start": "2026-11-25", "deadline_end": "2026-11-24"}),
            ("", {"deadline_end": "2026-02-30"}),
            ("", {"deadline_start": datetime(2026, 11, 23)}),
            ("", {"min_training_points": True}),
            ("", {"types": ["meeting"]}),
            ("", {"types": []}),
            ("", {"unknown": True}),
        ):
            with self.subTest(filters=filters), self.assertRaises(SearchFilterError):
                search_records((), query, filters=filters)
        with self.assertRaises(SearchFilterError):
            search_records((), None)
        with self.assertRaises(SearchFilterError):
            search_records((), sort="unknown")


if __name__ == "__main__":
    unittest.main()


def test_personal_type_filter_does_not_treat_every_private_task_as_personal():
    personal = map_task(task(type="personal", title="Owner planning"), scope="personal")
    assignment = map_task(task(id="99999999-9999-4999-8999-999999999999", type="assignment", title="Owner coursework"), scope="personal")
    records = (personal, assignment)
    assert search_records(records, "planning", filters={"types":["personal"]}).hits == (personal,)
    assert search_records(records, "", filters={"types":["assignment"]}).hits == (assignment,)
    assert search_records(records, "coursework", filters={"types":["personal"]}).hits == ()

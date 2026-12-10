"""Area 2 QA Tests: Registration ID format, concurrency (100 & 1000), and rollback resilience."""

import re
from concurrent.futures import ThreadPoolExecutor

from db import generate_registration_id, get_session


def test_qa_2_1_id_format_per_category(app_instance):
    expected = {
        "junior": r"^HNX-JR-\d{4}$",
        "college": r"^HNX-CS-\d{4}$",
        "faculty": r"^HNX-FR-\d{4}$",
        "professional": r"^HNX-IP-\d{4}$",
    }
    session = get_session()
    try:
        for cat, pattern in expected.items():
            rid = generate_registration_id(session, cat)
            assert re.match(pattern, rid)
        session.commit()
    finally:
        session.close()


def test_qa_2_2_concurrent_100_and_1000_id_generation(app_instance):
    def next_id(_):
        s = get_session()
        try:
            rid = generate_registration_id(s, "junior")
            s.commit()
            return rid
        finally:
            s.close()

    with ThreadPoolExecutor(max_workers=16) as pool:
        ids_100 = list(pool.map(next_id, range(100)))
    assert len(ids_100) == 100
    assert len(set(ids_100)) == 100

    with ThreadPoolExecutor(max_workers=24) as pool:
        ids_1000 = list(pool.map(next_id, range(1000)))
    assert len(ids_1000) == 1000
    assert len(set(ids_1000)) == 1000


def test_qa_2_3_sequence_continues_cleanly_after_failed_transaction(app_instance):
    s1 = get_session()
    try:
        id_before = generate_registration_id(s1, "faculty")
        s1.commit()
    finally:
        s1.close()

    # Simulate failed transaction rollback after generating ID
    s_fail = get_session()
    try:
        _ = generate_registration_id(s_fail, "faculty")
        s_fail.rollback()
    finally:
        s_fail.close()

    s2 = get_session()
    try:
        id_after = generate_registration_id(s2, "faculty")
        s2.commit()
    finally:
        s2.close()

    assert id_after != id_before
    assert int(id_after.split("-")[-1]) > int(id_before.split("-")[-1])

"""The « À faire » parser of the idea_tasks_v1 migration (spec 017, US4)."""

import importlib.util
from pathlib import Path

import pytest

MIGRATION = Path(__file__).resolve().parents[2] / "alembic" / "versions" / "20261130_idea_tasks.py"


def _load():
    spec = importlib.util.spec_from_file_location("idea_tasks_migration", MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


migration = _load()
parse_todo = migration.parse_todo


@pytest.mark.parametrize(
    "body, expected",
    [
        (
            "À faire (render, après essais) : rendus PETG noir et gris",
            ("Rendus PETG noir et gris", "render"),
        ),
        ("À faire (ship) : notice + GPSR\nDétails en dessous", ("Notice + GPSR", "ship")),
        ("À faire (render) :\n\n  rendus   de vente  \nsuite", ("Rendus de vente", "render")),
        ("À faire : vérifier la latte", ("Vérifier la latte", None)),
        ("À faire (plus tard) : x", ("X", None)),
        ("À faire (Test) - casser une éprouvette", ("Casser une éprouvette", "test")),
        ("a faire (ship): emballage", ("Emballage", "ship")),
        ("A FAIRE — photos", ("Photos", None)),
        ("  À faire (render)", ("À faire", "render")),
        ("À faire", ("À faire", None)),
    ],
)
def test_todo_notes_are_parsed(body, expected):
    assert parse_todo(body) == expected


@pytest.mark.parametrize(
    "body",
    [None, "", "Décision : PETG", "Il reste à faire les rendus", "À fairer x", "Afaire"],
)
def test_other_text_is_not_a_todo(body):
    assert parse_todo(body) is None


def test_long_title_is_cut_on_a_word_to_200():
    title, step = parse_todo("À faire (ship) : " + "mot " * 100)
    assert len(title) <= 200 and title.endswith("mot…") and step == "ship"


def test_title_is_the_first_sentence_of_a_paragraph():
    body = (
        "À faire (ship) : la fixation murale reste en option (décision du 2026-11-30). "
        "Le dossier de vente doit porter l'avertissement de basculement."
    )
    assert parse_todo(body) == (
        "La fixation murale reste en option (décision du 2026-11-30)",
        "ship",
    )


def test_version_numbers_do_not_end_the_sentence():
    assert parse_todo("À faire (render) : rendus v2.2 en PETG")[0] == "Rendus v2.2 en PETG"


def test_steps_match_the_application_list():
    from app.models.idea import IDEA_TASK_STEPS

    assert migration.STEPS == IDEA_TASK_STEPS

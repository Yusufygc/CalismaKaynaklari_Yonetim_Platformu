"""Temel SQLAlchemy modellerinin varsayilan degerleri, yardimcilari ve `__repr__` ciktilari."""
from models.category import Category
from models.resource import Highlight, Resource, ResourceStatus, Vocabulary, status_label
from models.saved_search import SavedSearch
from models.tag import Tag


def test_resource_defaults_and_repr(session):
    resource = Resource(title="Ornek Makale")
    session.add(resource)
    session.commit()

    assert resource.status == ResourceStatus.PLANNED
    assert resource.priority == 2
    assert resource.is_pinned is False
    assert resource.is_favorite is False
    assert resource.reading_minutes == 0
    assert "Ornek Makale" in repr(resource)
    assert ResourceStatus.PLANNED.value in repr(resource)


def test_status_label_handles_enum_string_and_unknown():
    assert status_label(ResourceStatus.INBOX) == ResourceStatus.INBOX.label
    assert status_label("COMPLETED") == ResourceStatus.COMPLETED.label
    assert status_label("UNKNOWN_STATUS") == "UNKNOWN_STATUS"


def test_category_tag_and_saved_search_defaults_and_repr(session):
    category = Category(name="Yapay Zeka", color_hex="#3B82F6")
    tag = Tag(name="llm")
    saved = SavedSearch(topic="transformers")
    session.add_all([category, tag, saved])
    session.commit()

    assert "Yapay Zeka" in repr(category)
    assert "llm" in repr(tag)
    assert saved.filters == {}
    assert saved.seen_ids == []
    assert saved.new_count == 0
    assert "transformers" in repr(saved)


def test_highlight_and_vocabulary_repr(session):
    resource = Resource(title="Kaynak")
    session.add(resource)
    session.flush()
    hl = Highlight(resource_id=resource.id, content="Onemli alinti")
    vocab = Vocabulary(resource_id=resource.id, word="entropy", translation="entropi")
    session.add_all([hl, vocab])
    session.commit()

    assert f"resource_id={resource.id}" in repr(hl)
    assert "entropy" in repr(vocab)
    assert vocab.mastery_level == 0

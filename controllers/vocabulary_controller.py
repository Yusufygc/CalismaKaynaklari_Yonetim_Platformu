from sqlalchemy.orm import Session

from controllers._guard import guarded
from core.events import event_bus
from services.vocabulary_service import VocabularyService


class VocabularyController:
    """Kelime (Vocabulary) islemleri icin UI sinirindaki hata yakalama/sinyal katmani."""

    def __init__(self, session: Session) -> None:
        self._svc = VocabularyService(session)

    @guarded("Kelime eklenemedi")
    def create_vocabulary(
        self, resource_id: int, word: str, translation: str, context_sentence: str | None = None
    ) -> object:
        vocabulary = self._svc.create_vocabulary(
            resource_id, word, translation, context_sentence
        )
        event_bus.vocabulary_added.emit(vocabulary.id)
        return vocabulary

    @guarded("Kelime silinemedi", False)
    def delete_vocabulary(self, vocabulary_id: int) -> bool:
        self._svc.delete_vocabulary(vocabulary_id)
        event_bus.vocabulary_deleted.emit(vocabulary_id)
        return True

    def load_all_vocabulary(self) -> list:
        return self._svc.get_all()

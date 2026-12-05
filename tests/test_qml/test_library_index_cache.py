"""LibraryIndexCache global event_bus'a baglansa da sahibi gidince serbest kalir (eski oturumu tutmaz)."""
import gc
import weakref

from core.events import event_bus
from ui_qml.context import LibraryIndexCache


class _Resources:
    def load_resources_with_filters(self, _filters):
        return []


def test_cache_released_after_owner_dropped(qapp):
    cache = LibraryIndexCache(_Resources())
    ref = weakref.ref(cache)
    del cache
    gc.collect()
    assert ref() is None
    event_bus.resource_added.emit(1)  # silinmis alici cokme uretmemeli


def test_cache_invalidated_by_resource_events(qapp):
    cache = LibraryIndexCache(_Resources())
    cache.get()
    event_bus.resource_updated.emit(1)
    assert cache._index is None

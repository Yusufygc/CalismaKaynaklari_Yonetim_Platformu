from workers.linkedin_resolve_worker import LinkedInResolveWorker


def _run(worker):
    received = []
    worker.signals.finished.connect(received.append)
    worker.run()
    assert len(received) == 1
    return received[0]


def test_resolves_links_without_mutating_input(qapp):
    posts = [{"urn": "urn:li:activity:1", "links": ["https://lnkd.in/a", "https://github.com/a/b"]}]
    resolver = lambda u: u.replace("https://lnkd.in/a", "https://arxiv.org/abs/1")

    result = _run(LinkedInResolveWorker(posts, resolver=resolver))

    assert result[0]["links"] == ["https://arxiv.org/abs/1", "https://github.com/a/b"]
    assert result[0]["urn"] == "urn:li:activity:1"
    assert posts[0]["links"] == ["https://lnkd.in/a", "https://github.com/a/b"]


def test_resolver_error_keeps_link(qapp):
    def boom(url):
        raise RuntimeError("ag yok")

    result = _run(LinkedInResolveWorker([{"urn": "u", "links": ["https://lnkd.in/a"]}], resolver=boom))

    assert result[0]["links"] == ["https://lnkd.in/a"]


def test_post_without_links(qapp):
    result = _run(LinkedInResolveWorker([{"urn": "u"}], resolver=lambda u: u))
    assert result[0]["links"] == []

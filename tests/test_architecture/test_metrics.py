"""Metrik ratchet'i (denetim bulgusu 15): esik asimlari yalnizca azalabilir.

Yeni bir asim ya da buyume test kirar. Bir asim azalinca/kalkinca da kirar: ALLOWED'i yeni degere indirin
ki kazanilan zemin geri kaybedilmesin. Esikler `scripts/code_metrics.py::THRESHOLDS`.
"""

ALLOWED = {
    "core/net_utils.py:safe_http_get": {"params": 6},
    "main.py:main": {"func_lines": 52},
    "pdfkit/app/annotations.py:AnnotationService": {"methods": 26},
    "pdfkit/app/annotations.py:AnnotationService.create_highlight": {"params": 11},
    "pdfkit/app/annotations.py:AnnotationService.create_term": {"params": 6},
    "pdfkit/app/annotations.py:AnnotationService.relink": {"params": 6},
    "pdfkit/app/reading.py:ReadingService.save": {"params": 7},
    "pdfkit/app/synthesis.py:SynthesisService._rows_of": {"cc": 11},
    "pdfkit/domain/anchoring.py:_resolve_segment": {"cc": 11},
    "pdfkit/domain/deeplink.py:parse_open_link": {"cc": 16},
    "pdfkit/domain/search.py:make_snippet": {"cc": 13},
    "pdfkit/domain/synthesis.py:make_matrix": {"cc": 14},
    "pdfkit/domain/vault_note.py:_annotation_lines": {"cc": 11},
    "pdfkit/domain/vault_summary.py:_entry_line": {"cc": 11},
    "pdfkit/ui/bridge.py:PdfBridge": {"class_lines": 404, "methods": 44},
    "pdfkit/ui/bridge.py:PdfBridge._locate": {"cc": 16},
    "pdfkit/ui/bridge.py:PdfBridge.notebookItems": {"cc": 16},
    "pdfkit/ui/library.py:PdfLibrary": {"methods": 31},
    "pdfkit/ui/library.py:PdfLibrary.__init__": {"params": 8},
    "pdfkit/ui/models.py:_AnnotationRow.of": {"cc": 14},
    "pdfkit/ui/session.py:DocumentSession.ensure_geometry": {"cc": 14},
    "services/linkedin_import_service.py:LinkedInImportService.import_post": {"cc": 12},
    "services/resource_service.py:ResourceService": {"methods": 22},
    "services/update_service.py:UpdateService.check_for_update": {"cc": 12},
    "ui_qml/bridge.py:QmlBridge": {"methods": 30},
    "ui_qml/bridge.py:QmlBridge.__init__": {"func_lines": 51},
    "ui_qml/bridges/library_bridge.py:LibraryBridge": {"methods": 26},
    "ui_qml/bridges/library_bridge.py:LibraryBridge.saveResource": {"cc": 13},
    "ui_qml/bridges/linkedin_bridge.py:LinkedInBridge": {"methods": 21},
    "ui_qml/bridges/reader_bridge.py:ReaderBridge": {"class_lines": 351, "methods": 31},
    "ui_qml/bridges/reader_bridge.py:ReaderBridge.openReader": {"cc": 14},
    "ui_qml/bridges/synthesis_bridge.py:SynthesisBridge": {"methods": 34},
    "ui_qml/bridges/triage_bridge.py:TriageBridge": {"methods": 22},
    "ui_qml/bridges/update_bridge.py:UpdateBridge": {"methods": 32},
    "ui_qml/export_view.py:export_view": {"cc": 11},
    "ui_qml/importers.py:PdfImporter._on_paper_found": {"cc": 12},
    "ui_qml/pdf_catalog.py:ResourceCatalog._info": {"cc": 11},
    "ui_qml/serializers.py:serialize_matrix": {"cc": 18},
    "utils/html_highlights.py:apply_highlights": {"cc": 11},
    "utils/linkedin_utils.py:resolve_short_link": {"cc": 12},
    "utils/pdf_reflow.py:reflow_page": {"cc": 24},
    "utils/url_utils.py:normalize_url": {"cc": 13},
    "utils/url_utils.py:youtube_video_id": {"cc": 12},
}


def test_no_new_or_grown_metric_violations(code_metrics):
    actual = code_metrics.violations()
    problems = [
        f"{key} {metric}={value} (izin: {ALLOWED.get(key, {}).get(metric, code_metrics.THRESHOLDS[metric])})"
        for key, metrics in actual.items()
        for metric, value in metrics.items()
        if value > ALLOWED.get(key, {}).get(metric, code_metrics.THRESHOLDS[metric])
    ]
    assert not problems, "Esik asimi buyudu ya da yeni asim var:\n" + "\n".join(sorted(problems))


def test_allowlist_tracks_improvements(code_metrics):
    actual = code_metrics.violations()
    stale = [
        f"{key} {metric}: izin {allowed}, simdi {actual.get(key, {}).get(metric, 'esik alti')}"
        for key, metrics in ALLOWED.items()
        for metric, allowed in metrics.items()
        if actual.get(key, {}).get(metric, 0) < allowed
    ]
    assert not stale, "Iyilesme var, ALLOWED'i guncelleyin:\n" + "\n".join(sorted(stale))


def test_cyclomatic_counts_branches_not_nested_functions(code_metrics):
    import ast

    tree = ast.parse(
        "def f(a, b):\n"
        "    if a and b:\n"
        "        return [x for x in a if x]\n"
        "    def inner():\n"
        "        if a: pass\n"
        "    return inner\n"
    )
    # 1 + if + and + (comprehension 1 + if 1); ic fonksiyon sayilmaz
    assert code_metrics.cyclomatic(tree.body[0]) == 5

from new_starter_onboarding_case import report


def test_report_writes_documents_and_charts(results, tmp_path):
    paths = report.write(results, tmp_path)
    assert (tmp_path / "BUSINESS_CASE.md").exists()
    assert len([p for p in paths if p.suffix == ".png"]) == 8
    text = (tmp_path / "BUSINESS_CASE.md").read_text()
    h = report.headline(results)
    assert report.gbp(h["npv"]) in text
    assert "```mermaid" in text
    assert "## 6. Risks" in text
    backlog = (tmp_path / "BACKLOG.md").read_text()
    assert backlog.count("```gherkin") == 8


def test_money_and_percent_formatting():
    assert report.gbp(1_234_567) == "£1.23m"
    assert report.gbp(45_600) == "£46k"
    assert report.gbp(-900) == "£-900"
    assert report.pct(0.256) == "26%"

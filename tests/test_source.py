from ultravision.models import CrossingName
from ultravision.source import discover_notice_urls


PAGE_URL = "https://www.topvision.gr/dioriga/"


def test_discovers_variable_notice_count_under_crossing_headings() -> None:
    html = """
    <section>
      <h4><b>ΠΟΣΕΙΔΩΝΙΑ</b></h4>
      <img src="image-bridge-status.php?old-cache-key">
      <img src="image-bridge-info.php?old-cache-key">
    </section>
    <section>
      <h4><b>ΙΣΘΜΙΑ</b></h4>
      <img src="image-bridge-combined-isthmia.php?old-cache-key">
    </section>
    """

    result = discover_notice_urls(html, PAGE_URL)

    assert len(result[CrossingName.POSEIDONIA]) == 2
    assert len(result[CrossingName.ISTHMIA]) == 1


def test_rejects_notice_urls_outside_the_upstream_origin() -> None:
    html = """
    <h4>ΠΟΣΕΙΔΩΝΙΑ</h4>
    <img src="https://attacker.example/image-bridge-status.php">
    """

    assert discover_notice_urls(html, PAGE_URL) == {}


def test_endpoint_name_is_preserved_but_not_interpreted() -> None:
    html = """
    <h4>ΙΣΘΜΙΑ</h4>
    <img src="image-bridge-open-with-schedule-isthmia.php?123">
    """

    result = discover_notice_urls(html, PAGE_URL)

    assert "open-with-schedule" in result[CrossingName.ISTHMIA][0]


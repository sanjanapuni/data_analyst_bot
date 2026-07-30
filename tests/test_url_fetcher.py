from app.url_fetcher import extract_urls, looks_like_dataset_url


def test_extract_and_classify_urls() -> None:
    urls = extract_urls([
        "Use https://example.com/data.csv and see https://example.com/page."
    ])
    assert urls == ["https://example.com/data.csv", "https://example.com/page"]
    assert looks_like_dataset_url(urls[0]) is True
    assert looks_like_dataset_url(urls[1]) is False

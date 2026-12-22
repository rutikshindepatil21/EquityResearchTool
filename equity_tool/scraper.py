# import requests
# from bs4 import BeautifulSoup

# def get_urls(site_name:str):
#     urls=[]
#     response=requests.get(site_name)
#     html_page=BeautifulSoup(response.text,'lxml')
#     tag_page=html_page.find_all('a',href=True)
#     for url in tag_page:
#         href=url['href']
#         if href.startswith('http' ) and "moneycontrol" and 'news' and 'business' in href and not any(x in href for x in ['login', 'register', 'javascript', '#','gamechangers']):
#          urls.append(href)
#     return list(set(urls))


import asyncio
import re
from urllib.parse import urljoin, urldefrag, urlparse, urlunparse

from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig, CacheMode


ARTICLE_URL_PATTERN = re.compile(r"-\d+(?:\.html)?(?:/)?$", re.IGNORECASE)


def is_moneycontrol_article_url(url: str) -> bool:
    if not isinstance(url, str):
        return False

    url = urldefrag(url.strip())[0]
    parsed = urlparse(url)
    hostname = (parsed.hostname or "").lower()
    if hostname != "moneycontrol.com" and not hostname.endswith(".moneycontrol.com"):
        return False
    if hostname not in {"www.moneycontrol.com", "moneycontrol.com"}:
        return False

    path = parsed.path.lower()
    if not ARTICLE_URL_PATTERN.search(path):
        return False
    if parsed.path.lower().endswith(".pdf"):
        return False
    return True


def clean_article_url(url: str) -> str | None:
    if not isinstance(url, str):
        return None

    url = urldefrag(url.strip())[0]
    if not url:
        return None

    if url.startswith("//"):
        url = f"https:{url}"
    elif url.startswith("/"):
        url = urljoin("https://www.moneycontrol.com", url)

    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        return None

    if is_moneycontrol_article_url(url):
        canonical = parsed._replace(
            scheme="https",
            netloc="www.moneycontrol.com",
            query="",
            fragment="",
        )
        return urlunparse(canonical)
    return None

async def get_urls(site_name:str):
    browser_conf = BrowserConfig(headless=True)  # or False to see the browser
    run_conf = CrawlerRunConfig(
        cache_mode=CacheMode.BYPASS
    )

    async with AsyncWebCrawler(config=browser_conf) as crawler:
        result = await crawler.arun(
            url=site_name,
            config=run_conf
        )

    urls = []
    links = getattr(result, "links", None)
    if isinstance(links, dict):
        for link_group in links.values():
            if isinstance(link_group, list):
                for link in link_group:
                    href = link.get("href") if isinstance(link, dict) else None
                    if href:
                        urls.append(href)

    if not urls:
        markdown = getattr(result.markdown, "raw_markdown", result.markdown)
        urls.extend(re.findall(r"https?://[^)\s]+", str(markdown)))

    cleaned_urls = []
    seen = set()
    for url in urls:
        cleaned_url = clean_article_url(urljoin(site_name, url) if isinstance(url, str) else "")
        if cleaned_url and cleaned_url not in seen:
            seen.add(cleaned_url)
            cleaned_urls.append(cleaned_url)
    return cleaned_urls


if __name__ == "__main__":
    site_name = "https://www.moneycontrol.com/news/"
    print(asyncio.run(get_urls(site_name)))
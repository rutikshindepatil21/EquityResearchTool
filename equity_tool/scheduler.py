from datetime import datetime

from equity_tool.config import URLS_FILE
from equity_tool.scraper import clean_article_url, get_urls


async def job():
    urls = await get_urls('https://www.moneycontrol.com/news/')
    print(f'scraped links:{len(urls)}')

    existing_urls = set()
    if URLS_FILE.exists():
        existing_urls = {
            canonical_url
            for line in URLS_FILE.read_text(encoding='utf-8').splitlines()
            if (canonical_url := clean_article_url(line.strip())) is not None
        }

    new_urls = []
    for link in urls:
        canonical_link = clean_article_url(link)
        if canonical_link and canonical_link not in existing_urls:
            new_urls.append(canonical_link)
            existing_urls.add(canonical_link)

    if new_urls:
        URLS_FILE.parent.mkdir(parents=True, exist_ok=True)
        with URLS_FILE.open('a', encoding='utf-8') as f:
            f.write(f"\n\n-----{datetime.now().date()}-----\n\n")
            for link in new_urls:
                f.write(link + '\n')
    else:
        print('No new links found')

    print(f'Added {len(new_urls)} new links to {URLS_FILE}')

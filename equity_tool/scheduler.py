from datetime import datetime

from equity_tool.config import URLS_FILE
from equity_tool.scraper import get_urls


def job():
    urls=get_urls('https://www.moneycontrol.com/news/')
    print(f'scraped links:{len(urls)}')
    with URLS_FILE.open('a', encoding='utf-8') as f:
        f.write(f"\n\n-----{datetime.now().date()}-----\n\n")
        for link in urls:
            f.write(link+ '\n')

    print(f'Saved to {URLS_FILE}')

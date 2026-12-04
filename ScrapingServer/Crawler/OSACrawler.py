import json

from ScrapingServer.Crawler.BaseCrawler.BaseCrawler import BaseCrawler, RawTask
from ScrapingServer.Crawler.BaseCrawler.BeautifulSoupCrawler import HTTPResponse, urlopen


class OSACrawler(BaseCrawler):
    def __init__(self):
        self.history_key = "OSAHistory"
        self.home_url = "https://ctsv.hcmus.edu.vn/api/news/latest?limit=10"
    
    def launch_engine(self, url: str):
        response: HTTPResponse = urlopen(url)
        data = json.loads(response.read().decode())
        response.close()
        return data["data"]
    
    def browse_page(self, articles: list[dict[str, str]]):
        raw_tasks: list[RawTask] = []
        
        for article in articles:
            try:
                raw_task = RawTask()
                
                link = "https://ctsv.hcmus.edu.vn/news/" + article["slug"]
                if link == self.last_post: break
                
                raw_task.link = link
                raw_task.title = article["title"]
                raw_task.description = article["summary"]
                raw_task.create_date = article["createdAt"]
                raw_task.type = article["category"]["name"]
                raw_task.content = self.convert_to_markdown(article["content"])
                
                raw_tasks.append(raw_task)
            except Exception as e:
                print(f"Error when parsing article item on HCMUS homepage: {e}")
        
        return raw_tasks[::-1]
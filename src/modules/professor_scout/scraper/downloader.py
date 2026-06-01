import os
import requests
import aiohttp
import asyncio

class PDFDownloader:
    def __init__(self, download_dir: str):
        self.download_dir = download_dir
        os.makedirs(download_dir, exist_ok=True)

    async def download(self, url: str, filename: str) -> str:
        """
        Downloads a file from a URL and saves it to the download directory.
        """
        if not url:
            return None
            
        filepath = os.path.join(self.download_dir, filename)
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url) as response:
                    if response.status == 200:
                        with open(filepath, 'wb') as f:
                            f.write(await response.read())
                        return filepath
                    else:
                        print(f"Failed to download {url}: Status {response.status}")
                        return None
        except Exception as e:
            print(f"Error downloading {url}: {e}")
            return None

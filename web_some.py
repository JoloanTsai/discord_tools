import asyncio
import aiohttp, time
from bs4 import BeautifulSoup
from concurrent.futures import ThreadPoolExecutor # 用於異步執行同步的解析操作
from urllib.parse import urlparse

executor = ThreadPoolExecutor()

async def get_link_preview(session, url, max_desc_length=30, timeout = 10):
    """
    這ai寫的 :P
    異步地從網址中擷取網站標題和簡短概覽。
    使用 aiohttp 進行異步網路 I/O。
    """
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
    }

    # try:
    # 1. 使用 aiohttp 進行異步網路請求，使用 'await' 讓出控制權
    async with session.get(url, headers=headers, timeout=timeout) as response:
        response.raise_for_status() # 檢查 HTTP 錯誤
        
        # 2. 異步獲取文字內容
        text = await response.text(encoding=response.charset or 'utf-8')
        
        # 3. 使用 asyncio.to_thread 異步執行同步的 BeautifulSoup 解析
        #    避免解析操作阻塞事件迴圈。
        soup = await asyncio.to_thread(BeautifulSoup, text, 'html.parser')
        
        # 4. 擷取邏輯與同步版本相同 (優先 Open Graph, 次之標準標籤)
        og_title_tag = soup.find('meta', property='og:title')
        og_desc_tag = soup.find('meta', property='og:description')

        title = og_title_tag['content'] if og_title_tag else None
        description = og_desc_tag['content'] if og_desc_tag else None
        
        if not title:
            title_tag = soup.find('title')
            title = title_tag.text if title_tag else "無標題"
        
        if not description:
            desc_tag = soup.find('meta', attrs={'name': 'description'})
            description = desc_tag['content'] if desc_tag else "無描述概覽"

        if len(description) > max_desc_length:
            summary = description[:max_desc_length] + '...'
        else:
            summary = description

        return {
            'url': url,
            'title': title.strip() if title else "無標題",
            'summary': summary.strip() if summary else "無描述概覽"
        }

    # except aiohttp.ClientError as e:
    #     return {
    #         'url': url,
    #         'title': f"錯誤：無法連線或處理網址 - {type(e).__name__}",
    #         'summary': "無法取得網頁資訊。"
    #     }
    # except Exception as e:
    #     return {
    #         'url': url,
    #         'title': f"處理錯誤：{type(e).__name__}",
    #         'summary': "解析網頁時發生錯誤。"
    #     }
    
async def main():
    urls = [
        "https://www.google.com", 
        # "https://www.yahoo.com",
        # "https://www.bing.com",
        "https://www.bilibili.com/video/BV1L71aBcEQh?vd_source=055f30fa9b27e64858768aa2c5c5cef7&spm_id_from=333.788.player.player_end_recommend&trackid=web_related_0.router-related-2206146-j2qzm.1765887427664.42" ,
        # "http://invalid.url" # 測試錯誤處理
    ]
    
    # 創建一個 ClientSession，這是 aiohttp 異步請求的標準做法
    async with aiohttp.ClientSession() as session:
        # 創建多個異步任務
        tasks = [get_link_preview(session, url, max_desc_length=30, timeout = 10) for url in urls]
        
        # 使用 asyncio.gather 同時執行所有任務
        results = await asyncio.gather(*tasks)
        
        for data in results:
            print("-" * 20)
            print(f"網址: {data['url']}")
            print(f"標題: {data['title']}")
            print(f"概覽: {data['summary']}")

async def web_preview(url:str, max_desc_length=30, timeout = 10) -> dict|None:
    '''
    return {
                'url': url,
                'title': title.strip() if title else "無標題",
                'summary': summary.strip() if summary else "無描述概覽"
            }
    如果報錯、url格式有錯 : return None
    '''
    async with aiohttp.ClientSession() as session:
        try :
            data = await get_link_preview(session, url, max_desc_length=max_desc_length, timeout=timeout,)
            return data
        except Exception as e:
            # print("解析網頁時發生錯誤。")
            # raise e
            return None
        print("-" * 20)
        print(f"網址: {data['url']}")
        print(f"標題: {data['title']}")
        print(f"概覽: {data['summary']}")

import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin

def get_link_preview_2(url, timeout=10, retry=2):
    """
    獲取網址的預覽資訊（標題、描述、圖片）
    增強版：模擬真實瀏覽器行為，避免被封鎖
    """
    # 使用完整的瀏覽器 User-Agent 和更多 headers
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8',
        'Accept-Language': 'zh-TW,zh;q=0.9,en-US;q=0.8,en;q=0.7',
        'Accept-Encoding': 'gzip, deflate, br',
        'DNT': '1',
        'Connection': 'keep-alive',
        'Upgrade-Insecure-Requests': '1',
        'Sec-Fetch-Dest': 'document',
        'Sec-Fetch-Mode': 'navigate',
        'Sec-Fetch-Site': 'none',
        'Sec-Fetch-User': '?1',
        'Cache-Control': 'max-age=0',
    }
    
    # 針對特定網站使用特殊處理
    if 'reddit.com' in url:
        # Reddit 需要特定的 User-Agent
        headers['User-Agent'] = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
    
    for attempt in range(retry):
        try:
            # 建立 session 以保持 cookies
            session = requests.Session()
            
            # 發送請求
            response = session.get(
                url, 
                headers=headers, 
                timeout=timeout,
                allow_redirects=True,
                stream=True
            )
            response.raise_for_status()
            
            # 只讀取前 500KB
            content = b''
            for chunk in response.iter_content(chunk_size=8192):
                content += chunk
                if len(content) > 500000:
                    break
            
            # 解析 HTML
            soup = BeautifulSoup(content, 'html.parser')
            
            # 初始化結果
            preview = {
                'url': url,
                'title': None,
                'description': None,
                'image': None,
                'site_name': None
            }
            
            # 1. 優先使用 Open Graph 標籤
            og_tags = {
                'title': soup.find('meta', property='og:title'),
                'description': soup.find('meta', property='og:description'),
                'image': soup.find('meta', property='og:image'),
                'site_name': soup.find('meta', property='og:site_name')
            }
            
            if og_tags['title']:
                preview['title'] = og_tags['title'].get('content', '').strip()
            if og_tags['description']:
                preview['description'] = og_tags['description'].get('content', '').strip()
            if og_tags['image']:
                preview['image'] = urljoin(url, og_tags['image'].get('content', ''))
            if og_tags['site_name']:
                preview['site_name'] = og_tags['site_name'].get('content', '').strip()
            
            # 2. 如果沒有 OG 標籤，使用一般 meta 標籤
            if not preview['title']:
                title_tag = soup.find('title')
                if title_tag and title_tag.string:
                    preview['title'] = title_tag.string.strip()
            
            if not preview['description']:
                meta_desc = soup.find('meta', attrs={'name': 'description'})
                if not meta_desc:
                    meta_desc = soup.find('meta', attrs={'property': 'description'})
                if meta_desc:
                    preview['description'] = meta_desc.get('content', '').strip()
            
            # 3. Twitter Card 標籤（備用）
            if not preview['title']:
                twitter_title = soup.find('meta', attrs={'name': 'twitter:title'})
                if twitter_title:
                    preview['title'] = twitter_title.get('content', '').strip()
            
            if not preview['description']:
                twitter_desc = soup.find('meta', attrs={'name': 'twitter:description'})
                if twitter_desc:
                    preview['description'] = twitter_desc.get('content', '').strip()
            
            if not preview['image']:
                twitter_image = soup.find('meta', attrs={'name': 'twitter:image'})
                if twitter_image:
                    preview['image'] = urljoin(url, twitter_image.get('content', ''))
            
            # 4. 如果還是沒有圖片，找第一個 img 標籤
            if not preview['image']:
                first_img = soup.find('img', src=True)
                if first_img:
                    img_src = first_img.get('src', '')
                    if img_src and not img_src.startswith('data:'):
                        preview['image'] = urljoin(url, img_src)
            
            # 清理數據
            for key in ['title', 'description']:
                if preview[key]:
                    preview[key] = preview[key].replace('\n', ' ').replace('\r', ' ')
                    preview[key] = ' '.join(preview[key].split())  # 移除多餘空白
            
            return preview
            
        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 403 and attempt < retry - 1:
                # 403 錯誤，稍等後重試
                print(f"⚠️  被封鎖，{2 ** attempt} 秒後重試...")
                time.sleep(2 ** attempt)
                continue
            return {'url': url, 'error': f'HTTP {e.response.status_code}: {str(e)}'}
        except requests.exceptions.Timeout:
            if attempt < retry - 1:
                continue
            return {'url': url, 'error': '請求超時'}
        except Exception as e:
            if attempt < retry - 1:
                time.sleep(1)
                continue
            return {'url': url, 'error': str(e)}
    
    return {'url': url, 'error': '重試次數已用盡'}


def print_preview(preview):
    """美化輸出預覽資訊"""
    if 'error' in preview:
        print(f"❌ 錯誤: {preview['error']}")
        return
    
    if preview.get('site_name'):
        print(f"🌐 網站: {preview['site_name']}")
    print(f"📌 標題: {preview['title'] or 'N/A'}")
    
    if preview.get('description'):
        desc = preview['description']
        if len(desc) > 150:
            desc = desc[:150] + '...'
        print(f"📝 描述: {desc}")
    else:
        print(f"📝 描述: N/A")
    
    print(f"🖼️  圖片: {preview['image'] or 'N/A'}")


# 使用範例
if __name__ == '__main__':
    test_urls = [
        'https://www.reddit.com/r/LocalLLaMA/comments/1nzn1mk/running_gptoss_openai_exclusively_on_amd_ryzen_ai/?tl=zh-hant',
        # 'https://www.youtube.com/watch?v=dQw4w9WgXcQ',
        # 'https://github.com/python/cpython',
        # 'https://www.ptt.cc/bbs/Gossiping/index.html',
    ]
    
    for url in test_urls:
        print(f"\n{'='*70}")
        print(f"🔗 {url}")
        print('='*70)
        
        preview = get_link_preview_2(url)
        print_preview(preview)

if __name__ == "__main__":
    # 啟動異步事件迴圈
    # asyncio.run(main())
    data = asyncio.run(web_preview("https://www.reddit.com/r/LocalLLaMA/comments/1nzn1mk/running_gptoss_openai_exclusively_on_amd_ryzen_ai/?tl=zh-hant" ))
    if data:
        print("-" * 20)
        print(f"網址: {data['url']}")
        print(f"標題: {data['title']}")
        print(f"概覽: {data['summary']}")
    else:
        print("Some thing is wrong!!")

'https://www.reddit.com/r/LocalLLaMA/comments/1nzn1mk/running_gptoss_openai_exclusively_on_amd_ryzen_ai'
# app.py
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import httpx
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("YouTubeProxy")

app = FastAPI(title="YouTube HLS Fetcher", docs_url=None, redoc_url=None)

class FetchRequest(BaseModel):
    id: str

@app.get("/m3u8")
async def get_hls(id: str):
    """
    获取 YouTube 直播 m3u8（通过 yt-dlp 模拟）
    使用方式：GET /m3u8?id=直播ID
    """
    if not id or len(id) < 5:
        raise HTTPException(400, "Invalid video ID")

    # 策略：先尝试直接拼接（部分直播有效），失败则 fallback 到模拟请求
    candidates = [
        # 1. 尝试标准 manifest（对部分直播有效）
        f"https://manifest.googlevideo.com/api/manifest/hls_playlist/expire/{int(__import__('time').time()) + 3600}/ei/xxx/ip/0.0.0.0/id/{id}/itag/96/source/yt_live_broadcast/requiressl/yes/ratebypass/yes/live/1/sgoap/gir%3Dyes%3Bitag%3D140/sgovs/gir%3Dyes/hls_chunk_host/r1---sn-4g5ednsd.googlevideo.com/playlist_duration/30/manifest_duration/30/dover/11/keepalive/yes/fexp/24001373,24007246/mt/1710000000/sparams/expire,ei,ip,id,itag,source,requiressl,ratebypass,live,sgoap,sgovs,playlist_duration,manifest_duration,dover,keepalive,fexp/stcpt/0/stripes/1/vprv/1",
        
        # 2. fallback: 请求 YouTube 页面提取（轻量版，无 js 渲染）
        f"https://www.youtube.com/watch?v={id}"
    ]

    async with httpx.AsyncClient(timeout=10.0) as client:
        for i, url in enumerate(candidates):
            try:
                if i == 0:
                    # 直接请求 manifest（加必要头）
                    headers = {
                        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                        "Accept": "*/*",
                        "Origin": "https://www.youtube.com",
                        "Referer": f"https://www.youtube.com/watch?v={id}",
                    }
                    resp = await client.get(url, headers=headers)
                    if resp.status_code == 200 and "EXTM3U" in resp.text[:200]:
                        logger.info(f"✅ Got m3u8 from candidate {i+1} for {id}")
                        return {"url": url}
                else:
                    # 请求页面，尝试找 hlsManifestUrl（简化版）
                    headers = {
                        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36"
                    }
                    resp = await client.get(url, headers=headers)
                    if resp.status_code == 200:
                        text = resp.text
                        if '"hlsManifestUrl"' in text:
                            start = text.find('"hlsManifestUrl":"') + 18
                            end = text.find('"', start)
                            real_url = text[start:end].replace('\\/', '/')
                            if real_url.startswith('http'):
                                logger.info(f"✅ Extracted m3u8 from page for {id}")
                                return {"url": real_url}
            except Exception as e:
                logger.warning(f"Try {i+1} failed for {id}: {e}")

    raise HTTPException(502, "Failed to get HLS manifest. Try a public live stream.")

# 健康检查
@app.get("/health")
async def health():
    return {"status": "ok"}


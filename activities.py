import os
import asyncio
import logging
import httpx
from temporalio import activity
from typing import Dict, Any, List

# Local imports
from audio_subtitles import generate_audio, extract_word_timestamps, generate_ass_subtitles
from video_providers import ProviderManager, QuotaExhaustedException
from video_compositor import VideoCompositor, FFmpegCompositionError
from youtube_uploader import YouTubeManager

logger = logging.getLogger(__name__)

@activity.defn
async def generate_script(topic: str) -> Dict[str, str]:
    """Zavolá API pro vygenerování scénáře a promptu pro pozadí."""
    activity.logger.info(f"Generating script for topic: {topic}")
    
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("GEMINI_API_KEY is not set.")
        
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"

    system_prompt = """
    Jsi expert na tvorbu virových YouTube Shorts.
    Na základě uživatelem zadaného tématu vygeneruj dvě věci:
    1. 'script': krátký, chytlavý text (30-40 slov) ideální pro TTS. Musí být v angličtině. Pamatuj, že se to bude jen číst.
    2. 'visual_prompt': prompt v angličtině pro generátor videa (např. Kling/Runway), který perfektně vizuálně popisuje scénář (zaměř se na atmosféru, objekty, prostředí, bez textu). Max 2 věty.
    Vrať odpověď jako čistý JSON s klíči 'script' a 'visual_prompt'. Nepsat žádné markdown bloky, jen a pouze platný JSON.
    """

    payload = {
        "systemInstruction": {
            "parts": [{"text": system_prompt}]
        },
        "contents": [
            {
                "parts": [{"text": f"Topic: {topic}"}]
            }
        ],
        "generationConfig": {
            "responseMimeType": "application/json"
        }
    }

    async with httpx.AsyncClient() as client:
        response = await client.post(
            url,
            headers={
                "Content-Type": "application/json"
            },
            json=payload,
            timeout=30.0
        )
        response.raise_for_status()
        data = response.json()
        
    import json
    content = data["candidates"][0]["content"]["parts"][0]["text"]
    
    # Fallback pro vyčištění markdownu, pokud model JSON format nedodrží stoprocentně
    if content.startswith("```json"):
        content = content.replace("```json\\n", "").replace("```", "")
    
    result = json.loads(content)
    # Ensure keys are present fallback
    if 'script' not in result:
        result['script'] = f"Did you know about {topic}? It's absolutely fascinating!"
    if 'visual_prompt' not in result:
        result['visual_prompt'] = f"Cinematic shot of {topic}, high quality, 4k."
        
    return result

@activity.defn
async def generate_audio_and_subs(script: str) -> Dict[str, str]:
    """Generuje hlas z textu a odpovídající .ass titulky."""
    activity.logger.info("Generating audio and subtitles...")
    
    import time
    import tempfile
    
    # Creates unique temporary filenames
    ts = int(time.time())
    temp_dir = tempfile.gettempdir()
    audio_path = os.path.join(temp_dir, f"audio_{ts}.mp3")
    ass_path = os.path.join(temp_dir, f"subs_{ts}.ass")
    
    # Generate MP3
    await generate_audio(text=script, output_path=audio_path)
    
    # Extract timestamps synchronously in a separate thread
    word_timestamps = await asyncio.to_thread(extract_word_timestamps, audio_path)
    
    # Generate ASS
    generate_ass_subtitles(word_timestamps, output_path=ass_path, words_per_chunk=4)
    
    return {
        "audio_path": audio_path,
        "ass_path": ass_path
    }

@activity.defn
async def generate_video_bg(bg_prompt: str) -> str:
    """Použije ProviderManager k vygenerování a stažení videa na pozadí."""
    activity.logger.info(f"Generating video background for prompt: {bg_prompt}")
    
    manager = ProviderManager()
    job_id, provider_name = await manager.execute_generation(bg_prompt)
    activity.logger.info(f"Generation started successfully with job ID {job_id} using provider {provider_name}.")
    
    provider = manager.providers[provider_name]
    
    # Polling status
    video_url = None
    for _ in range(40): # Max wait time around ~20 mins (30s * 40)
        status_info = await provider.check_status(job_id)
        if status_info.get("status") == "completed":
            video_url = status_info.get("url")
            break
        elif status_info.get("status") == "failed":
            raise Exception(f"Video generation failed at provider {provider_name}.")
            
        # Záměrně prodlouženo simulované "spící" okno na 5s, ale v realu klidně 30s
        await asyncio.sleep(5)
    
    if not video_url:
        raise TimeoutError("Video generation polling timed out.")
        
    # Download the video
    import time
    import tempfile
    ts = int(time.time())
    local_path = os.path.join(tempfile.gettempdir(), f"bg_{ts}.mp4")
    
    # NOTE: Jelikož provider obvykle vrací mock_url, raději stvořím mock dummy mp4 pokud url vypadá jako mock
    if "mock" in video_url:
        activity.logger.info(f"Detected mock URL '{video_url}', generating empty black video clip as stub...")
        cmd = ['ffmpeg', '-y', '-f', 'lavfi', '-i', 'color=c=black:s=1080x1920:d=5', local_path]
        try:
            proc = await asyncio.create_subprocess_exec(*cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
            await proc.communicate()
        except FileNotFoundError:
            activity.logger.warning("FFmpeg not found. Creating a 0-byte dummy video.")
            with open(local_path, "wb") as f:
                f.write(b"")
    else:
        activity.logger.info(f"Downloading video from {video_url} to {local_path}...")
        async with httpx.AsyncClient() as client:
            resp = await client.get(video_url, timeout=60.0)
            resp.raise_for_status()
            with open(local_path, "wb") as f:
                f.write(resp.content)
                
    return local_path

@activity.defn
async def compose_final_video(video_paths: List[str], audio_path: str, subtitle_path: str) -> str:
    """Spustí skládání FFmpeg přes VideoCompositor."""
    activity.logger.info(f"Composing final video from {video_paths[0]}, audio {audio_path}, subs {subtitle_path}")
    
    # We expect at least one video. If multiple, we just use the first one and loop it
    # True composition of multiple might use concat filter, but VideoCompositor supports one currently
    base_video_path = video_paths[0] 
    
    import time
    import tempfile
    output_path = os.path.join(tempfile.gettempdir(), f"final_video_{int(time.time())}.mp4")
    
    compositor = VideoCompositor()
    result_path = await compositor.compose_shorts(
        base_video_path=base_video_path,
        audio_path=audio_path,
        subtitle_path=subtitle_path,
        output_path=output_path
    )
    return result_path

@activity.defn
async def upload_to_youtube(video_path: str, title: str, description: str, db_video_id: str) -> str:
    """Nahrává finální video na YouTube a ověří zdraví kanálu ještě před nahráním."""
    activity.logger.info(f"Uploading video {video_path} to YouTube for db id {db_video_id}")
    
    manager = YouTubeManager()
    
    # 1. Health check
    activity.logger.info("Checking channel health...")
    is_shadowbanned = manager.check_channel_health()
    if is_shadowbanned:
        activity.logger.warning("Channel shadowban risk detected! Pausing or warning...")
        # Lze případně vyhodit výjimku pro zastavení workflow, anebo jen logovat.
        # Pro mock zanecháme pokus o nahrání
        
    # 2. Upload
    activity.logger.info("Executing upload_short...")
    youtube_id = manager.upload_short(
        video_path=video_path,
        title=title,
        description=description,
        db_video_id=int(db_video_id) if db_video_id.isdigit() else db_video_id
    )
    
    return f"https://youtube.com/shorts/{youtube_id}"

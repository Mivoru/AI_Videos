import os
import time
import abc
import datetime
import logging
from typing import Tuple, Optional, Dict, Any
import jwt
import httpx

from db import get_db_connection

logger = logging.getLogger(__name__)

class QuotaExhaustedException(Exception):
    """Vlastní výjimka vyhozená ve chvíli, kdy jsou všechny limity vyčerpány u všech providerů."""
    pass


class VideoProvider(abc.ABC):
    """Abstraktní třída reprezentující poskytovatele pro generování videí."""
    
    @abc.abstractmethod
    async def generate_video(self, prompt: str) -> str:
        """
        Zahájí generování videa na základě promptu.
        
        Args:
            prompt: Textové zadání pro vygenerování videa.
            
        Returns:
            job_id (str): Identifikátor úlohy.
        """
        ...

    @abc.abstractmethod
    async def check_status(self, job_id: str) -> Dict[str, Any]:
        """
        Zkontroluje stav úlohy generování videa.
        
        Args:
            job_id: Identifikátor úlohy z generate_video.
            
        Returns:
            dict: Obsahující minimálně 'status' a volitelně 'url' s hotovým videem.
        """
        ...


class KlingProvider(VideoProvider):
    """Implementace VideoProvider pro Kling API."""
    
    def __init__(self):
        self.access_key = os.getenv("KLING_ACCESS_KEY")
        self.secret_key = os.getenv("KLING_SECRET_KEY")
        if not self.access_key or not self.secret_key:
            logger.warning("KLING_ACCESS_KEY or KLING_SECRET_KEY is not set.")
        
        self.api_url = "https://kling.api.mock/v1/videos/generate"
        self.status_url = "https://kling.api.mock/v1/videos/status"

    def _generate_jwt(self) -> str:
        """Vytváří JWT token s expirací do 30 minut pro Kling API."""
        if not self.access_key or not self.secret_key:
            return "mocked_jwt_token_missing_credentials"
            
        headers = {
            "alg": "HS256",
            "typ": "JWT"
        }
        
        payload = {
            "iss": self.access_key,
            "exp": int(time.time()) + 1800,  # Platnost 30 minut
            "nbf": int(time.time()) - 5      # Token je platný od chvíle před 5s (prevence hodinových odchylek)
        }
        
        # Tyto parametry přesně rezonují s požadavky knihovny PyJWT
        token = jwt.encode(payload, self.secret_key, algorithm="HS256", headers=headers)
        return token

    async def generate_video(self, prompt: str) -> str:
        token = self._generate_jwt()
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json"
        }
        
        # Zde by v produkci proběhlo reálné odeslání požadavku přes httpx.
        async with httpx.AsyncClient() as client:
            try:
                # Mockujeme zavolání API, které by normálně vypadalo jako:
                # response = await client.post(self.api_url, headers=headers, json={"prompt": prompt})
                # response.raise_for_status()
                pass
            except httpx.HTTPError as e:
                logger.error(f"Kling API Network Error: {e}")
                raise
                
        # Simulované job ID
        return f"kling_job_{int(time.time())}"

    async def check_status(self, job_id: str) -> Dict[str, Any]:
        token = self._generate_jwt()
        headers = {
            "Authorization": f"Bearer {token}"
        }
        
        async with httpx.AsyncClient() as client:
            try:
                # Mockujeme ověření stavu:
                # response = await client.get(f"{self.status_url}/{job_id}", headers=headers)
                # response.raise_for_status()
                pass
            except httpx.HTTPError as e:
                logger.error(f"Kling API Check Status Error: {e}")
                raise
                
        return {
            "status": "completed",
            "url": f"https://mock-kling-storage.com/{job_id}.mp4"
        }


class RunwayProvider(VideoProvider):
    """Implementace VideoProvider pro Runway API."""
    
    def __init__(self):
        self.api_key = os.getenv("RUNWAY_API_KEY")
        if not self.api_key:
            logger.warning("RUNWAY_API_KEY is not set.")
        
        self.api_url = "https://runway.api.mock/v1/videos/generate"
        self.status_url = "https://runway.api.mock/v1/videos/status"

    async def generate_video(self, prompt: str) -> str:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "X-Runway-Version": "2024-11-06"
        }
        
        async with httpx.AsyncClient() as client:
            try:
                # Mockujeme odeslání:
                # response = await client.post(self.api_url, headers=headers, json={"promptText": prompt})
                # response.raise_for_status()
                pass
            except httpx.HTTPError as e:
                logger.error(f"Runway API Network Error: {e}")
                raise
                
        return f"runway_job_{int(time.time())}"
        
    async def check_status(self, job_id: str) -> Dict[str, Any]:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "X-Runway-Version": "2024-11-06"
        }
        
        async with httpx.AsyncClient() as client:
            try:
                # Mockujeme zjištění stavu:
                # response = await client.get(f"{self.status_url}/{job_id}", headers=headers)
                # response.raise_for_status()
                pass
            except httpx.HTTPError as e:
                logger.error(f"Runway API Check Status Error: {e}")
                raise
                
        return {
            "status": "completed",
            "url": f"https://mock-runway-storage.com/{job_id}.mp4"
        }


class GrokVideoProvider(VideoProvider):
    """Implementace VideoProvider pro xAI Grok API."""
    
    def __init__(self):
        self.api_key = os.getenv("GROK_API_KEY")
        if not self.api_key:
            logger.warning("GROK_API_KEY is not set.")
        
        self.api_url = "https://api.x.ai/v1/videos/generations"
        self.status_url = "https://api.x.ai/v1/videos"

    async def generate_video(self, prompt: str) -> str:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        
        data = {
            "model": "grok-imagine-video",
            "prompt": prompt,
            "aspect_ratio": "9:16",
            "resolution": "720p",
            "duration": 10
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.post(self.api_url, headers=headers, json=data)
            response.raise_for_status()
            result = response.json()
            return result["request_id"]
        
    async def check_status(self, job_id: str) -> Dict[str, Any]:
        headers = {
            "Authorization": f"Bearer {self.api_key}"
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.get(f"{self.status_url}/{job_id}", headers=headers)
            response.raise_for_status()
            result = response.json()
            
            logger.info(f"Grok API status response: {result}")
            
            if result.get("status") == "done":
                return {
                    "status": "completed",
                    "video_url": result["video"]["url"]
                }
            else:
                return {"status": "processing"}


class JSON2VideoProvider(VideoProvider):
    """Implementace VideoProvider pro JSON2Video API."""
    
    def __init__(self):
        self.api_key = os.getenv("JSON2VIDEO_API_KEY")
        if not self.api_key:
            logger.warning("JSON2VIDEO_API_KEY is not set.")
        
        self.api_url = "https://api.json2video.com/v1/videos"

    async def generate_video(self, prompt: str) -> str:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        
        data = {
            "script": prompt,
            "resolution": "720p",
            "duration": 10
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.post(self.api_url, headers=headers, json=data)
            response.raise_for_status()
            result = response.json()
            return result["id"]
        
    async def check_status(self, job_id: str) -> Dict[str, Any]:
        headers = {
            "Authorization": f"Bearer {self.api_key}"
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.get(f"{self.api_url}/{job_id}", headers=headers)
            response.raise_for_status()
            result = response.json()
            
            if result.get("status") == "completed":
                return {
                    "status": "completed",
                    "video_url": result["url"]
                }
            else:
                return {"status": "processing"}


class CreatomateProvider(VideoProvider):
    """Implementace VideoProvider pro Creatomate API."""
    
    def __init__(self):
        self.api_key = os.getenv("CREATOMATE_API_KEY")
        if not self.api_key:
            logger.warning("CREATOMATE_API_KEY is not set.")
        
        self.api_url = "https://api.creatomate.com/v1/renders"

    async def generate_video(self, prompt: str) -> str:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        
        data = {
            "template_id": "some_template",  # Assuming a template is needed
            "modifications": [
                {
                    "name": "text",
                    "text": prompt
                }
            ]
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.post(self.api_url, headers=headers, json=data)
            response.raise_for_status()
            result = response.json()
            return result["id"]
        
    async def check_status(self, job_id: str) -> Dict[str, Any]:
        headers = {
            "Authorization": f"Bearer {self.api_key}"
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.get(f"{self.api_url}/{job_id}", headers=headers)
            response.raise_for_status()
            result = response.json()
            
            if result.get("status") == "succeeded":
                return {
                    "status": "completed",
                    "video_url": result["url"]
                }
            else:
                return {"status": "processing"}


class MinimaxProvider(VideoProvider):
    """Implementace VideoProvider pro Minimax API."""
    
    def __init__(self):
        self.api_key = os.getenv("MINIMAX_API_KEY")
        if not self.api_key:
            logger.warning("MINIMAX_API_KEY is not set.")
        
        self.api_url = "https://api.minimax.chat/v1/video_generation"

    async def generate_video(self, prompt: str) -> str:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        
        data = {
            "prompt": prompt,
            "model": "video-01",
            "aspect_ratio": "9:16"
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.post(self.api_url, headers=headers, json=data)
            response.raise_for_status()
            result = response.json()
            return result["task_id"]
        
    async def check_status(self, job_id: str) -> Dict[str, Any]:
        headers = {
            "Authorization": f"Bearer {self.api_key}"
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.get(f"{self.api_url}/status/{job_id}", headers=headers)
            response.raise_for_status()
            result = response.json()
            
            if result.get("status") == "success":
                return {
                    "status": "completed",
                    "video_url": result["video_url"]
                }
            else:
                return {"status": "processing"}


class ProviderManager:
    """Správce, který vybírá vhodného poskytovatele s ohledem na databázi limitů."""
    
    def __init__(self):
        # Inicializace dostupných providerů a namapování názvů tabulky k instancím
        self.providers: Dict[str, VideoProvider] = {
            "kling": KlingProvider(),
            "runway": RunwayProvider(),
            "grok": GrokVideoProvider(),
            "json2video": JSON2VideoProvider(),
            "creatomate": CreatomateProvider(),
            "minimax": MinimaxProvider()
        }

    def get_available_provider(self) -> Optional[str]:
        """Najde v tabulce prvního dostupného providera pod denním limitem, prioritně podle priority."""
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT provider_name FROM api_quotas WHERE used_today < daily_limit ORDER BY priority DESC, RANDOM() LIMIT 1"
            )
            row = cursor.fetchone()
            if row:
                return row['provider_name']
        return None

    def mark_provider_exhausted(self, provider_name: str):
        """Nastaví denní využití na naprosté maximum, aby nebyl už vybrán get_available_provider()."""
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE api_quotas SET used_today = daily_limit WHERE provider_name = ?",
                (provider_name,)
            )

    def _increment_provider_usage(self, provider_name: str):
        """Inkrementuje úspěšný pokus v DB pro rotátora limitů."""
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE api_quotas SET used_today = used_today + 1 WHERE provider_name = ?",
                (provider_name,)
            )

    async def execute_generation(self, prompt: str) -> Tuple[str, str]:
        """
        Zkusí zavolat dostupného providera. V případě HTTP 429 či podobných
        vyčerpá limit v databázi, pokusí se využít dalšího dostupného rotátora a v případě
        kompletního spotřebování kvót vyhodí QuotaExhaustedException.
        
        Vrací (job_id, provider_name)
        """
        while True:
            provider_name = self.get_available_provider()
            
            if not provider_name:
                raise QuotaExhaustedException("Limity jsou absolutně vyčerpány u všech dostupných providerů.")
                
            provider = self.providers.get(provider_name)
            if not provider:
                # Fail-safe mechanismus; např. pokud je v DB záznam o neimplementovaném providerovi
                self.mark_provider_exhausted(provider_name)
                continue

            try:
                job_id = await provider.generate_video(prompt)
                self._increment_provider_usage(provider_name)
                return job_id, provider_name
                
            except httpx.HTTPStatusError as e:
                # Ošetření limitů API chybami 429 (Too Many Requests) nebo 402 (Payment Required)
                if e.response.status_code in [429, 402]:
                    logger.warning(f"Zaznamenáno vyčerpání kvóty pro '{provider_name}' na API (Status {e.response.status_code}).")
                    self.mark_provider_exhausted(provider_name)
                    continue
                else:
                    logger.error(f"Neznámá HTTP chyba u videoprovidera {provider_name}: {e}")
                    raise e
                    
            except Exception as e:
                # Ošetří například výjimky kolem pádu sítě z httpx.RequestError 
                # Chceme nechat případ logovat a vyhodit ven, nechceme bezdůvodně vyčerpat providery
                logger.error(f"Sítová nebo jiná neočekávaná chyba (provident: {provider_name}): {e}")
                raise e
        
        raise RuntimeError("Unreachable")

if __name__ == "__main__":
    import asyncio
    from db import initialize_db
    
    # Setup logging to see outputs
    logging.basicConfig(level=logging.INFO)
    
    async def test():
        print("--- Inicializace DB ---")
        initialize_db()
        
        # Insert test quotas if not present
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("INSERT OR IGNORE INTO api_quotas (provider_name, daily_limit, reset_timestamp, priority) VALUES ('kling', 10, datetime('now', '+1 day'), 0)")
            cursor.execute("INSERT OR IGNORE INTO api_quotas (provider_name, daily_limit, reset_timestamp, priority) VALUES ('runway', 5, datetime('now', '+1 day'), 0)")
            cursor.execute("INSERT OR IGNORE INTO api_quotas (provider_name, daily_limit, reset_timestamp, priority) VALUES ('grok', 20, datetime('now', '+1 day'), 10)")
            cursor.execute("INSERT OR IGNORE INTO api_quotas (provider_name, daily_limit, reset_timestamp, priority) VALUES ('json2video', 15, datetime('now', '+1 day'), 0)")
            cursor.execute("INSERT OR IGNORE INTO api_quotas (provider_name, daily_limit, reset_timestamp, priority) VALUES ('creatomate', 12, datetime('now', '+1 day'), 0)")
            cursor.execute("INSERT OR IGNORE INTO api_quotas (provider_name, daily_limit, reset_timestamp, priority) VALUES ('minimax', 8, datetime('now', '+1 day'), 0)")
            
        print("\n--- Testování ProviderManageru ---")
        manager = ProviderManager()
        
        # Test Kling token generation specifically
        kling = manager.providers["kling"]
        assert isinstance(kling, KlingProvider)
        print(f"Test Kling JWT Token: {kling._generate_jwt()}")
        
        # Test generate execution
        try:
            job_id, provider_name = await manager.execute_generation("Cinematic shot of a cybernetic city")
            print(f"Vygenerován job: {job_id} přes {provider_name}")
            
            # Status check
            provider = manager.providers[provider_name]
            status = await provider.check_status(job_id)
            print(f"Status jobu {job_id}: {status}")
            
        except QuotaExhaustedException as e:
            print("Chyba:", e)
            
    asyncio.run(test())

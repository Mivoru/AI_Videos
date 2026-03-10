import os
import asyncio
import httpx
from dotenv import load_dotenv

load_dotenv()

async def test_xai():
    api_key = os.getenv("GROK_API_KEY")
    url = "https://api.x.ai/v1/chat/completions"
    model = "grok-2-latest"
    topic = "The secret of Black Holes"
    
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": "You are a helpful assistant."},
            {"role": "user", "content": f"Topic: {topic}"}
        ],
        "response_format": None
    }
    
    print(f"Sending payload to {url}: \n{payload}")

    async with httpx.AsyncClient() as client:
        response = await client.post(
            url,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json"
            },
            json=payload,
            timeout=30.0
        )
        print(f"Status Code: {response.status_code}")
        print(f"Response Body: {response.text}")

if __name__ == "__main__":
    asyncio.run(test_xai())

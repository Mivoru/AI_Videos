import asyncio
import time
from dotenv import load_dotenv

load_dotenv()

from temporalio.client import Client
from workflows import VideoGenerationWorkflow
from db import get_db_connection, initialize_db

async def main():
    # Ujistíme se, že databáze existuje
    initialize_db()
    
    # Připojení k Temporal serveru
    print("Connecting to Temporal client...")
    client = await Client.connect("localhost:7233")
    
    topic = "The secret of Black Holes"
    
    # Vytvoření záznamu v databázi pro zisk ID
    print(f"Creating DB record for topic: '{topic}'")
    with get_db_connection() as conn:
        cursor = conn.cursor()
        # Generujeme unikátní string ID, jak očekává schéma
        video_id = f"vid_{int(time.time())}"
        cursor.execute(
            "INSERT INTO videos (id, topic, status) VALUES (?, ?, ?)",
            (video_id, topic, "processing")
        )
    
    print(f"Starting VideoGenerationWorkflow for video_id: {video_id}...")
    
    # Spuštění workflow
    handle = await client.start_workflow(
        VideoGenerationWorkflow.run,
        args=[topic, video_id],
        id=f"video-workflow-{video_id}",
        task_queue="video-generation-queue",
    )
    
    print(f"Workflow started with ID: {handle.id}")
    print("Waiting for workflow to complete...")
    
    # Čekání na výsledek
    result = await handle.result()
    
    print("\n--- Workflow Completed ---")
    print(f"Status: {result.get('status')}")
    print(f"YouTube URL: {result.get('youtube_url')}")
    
    # Zkontrolujeme DB
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT status FROM videos WHERE id = ?", (video_id,))
        row = cursor.fetchone()
        if row:
            print(f"Final DB Status: {row['status']}")

if __name__ == "__main__":
    asyncio.run(main())

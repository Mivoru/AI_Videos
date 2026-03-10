import asyncio
import os
from dotenv import load_dotenv

load_dotenv()

import signal
from temporalio.client import Client
from temporalio.worker import Worker
from db import initialize_db

# Načtení nových aktivit
from activities import (
    generate_script,
    generate_audio_and_subs,
    generate_video_bg,
    compose_final_video,
    upload_to_youtube,
)
from workflows import VideoGenerationWorkflow

async def main():
    # Inicializace databáze (zajistí existenci tabulek)
    initialize_db()

    temporal_host = os.getenv("TEMPORAL_HOST", "localhost:7233")
    print(f"Connecting to Temporal Server at {temporal_host}...")
    try:
        client = await Client.connect(temporal_host)
    except Exception as e:
        print(f"Failed to connect to Temporal server at {temporal_host}. Ensure it is running.")
        print(f"Error: {e}")
        return

    # Registrace nových aktivit
    activities = [
        generate_script,
        generate_audio_and_subs,
        generate_video_bg,
        compose_final_video,
        upload_to_youtube,
    ]
    
    workflows = [
        VideoGenerationWorkflow
    ]

    print("Registering worker on task queue 'video-generation-queue'...")
    worker = Worker(
        client,
        task_queue="video-generation-queue",
        workflows=workflows,
        activities=activities,
    )

    print("Worker started. Press Ctrl+C to shutdown.")
    try:
        await worker.run()
    except asyncio.CancelledError:
        print("Worker cancelled. Shutting down...")

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nWorker shutdown requested by user.")

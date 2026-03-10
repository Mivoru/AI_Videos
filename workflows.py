import asyncio
from datetime import timedelta
from temporalio import workflow
from temporalio.common import RetryPolicy

# Import activity definitions. Since this module might be processed by the Temporal worker
# parsing AST without all modules present, we defer importing them if executed indirectly.
with workflow.unsafe.imports_passed_through():
    import activities

@workflow.defn
class VideoGenerationWorkflow:
    @workflow.run
    async def run(self, topic: str, video_id: str) -> dict:
        """
        Orchestrates the entire video generation process.
        Input: topic (str), video_id (str)
        Output: dict containing final state and YouTube URL
        """
        
        # Configure default retry policy common to most activities
        default_retry_policy = RetryPolicy(
            initial_interval=timedelta(seconds=2),
            backoff_coefficient=2.0,
            maximum_interval=timedelta(minutes=1),
            maximum_attempts=5,
        )
        
        # Robust retry policy specifically for video generation API
        # Due to long waits and potential timeouts/rate limits
        video_bg_retry_policy = RetryPolicy(
            initial_interval=timedelta(seconds=10),
            backoff_coefficient=1.5,
            maximum_interval=timedelta(minutes=3),
            maximum_attempts=10, 
            non_retryable_error_types=["QuotaExhaustedException"] # From video_providers
        )

        # 1. Generate Script and BG Prompt
        script_output: dict = await workflow.execute_activity(
            activities.generate_script,
            topic,
            start_to_close_timeout=timedelta(minutes=5),
            retry_policy=default_retry_policy
        )
        
        script_text = script_output["script"]
        bg_prompt = script_output["visual_prompt"]

        # 2 + 3. Generate Audio/Subs and Video Background in PARALLEL
        # Since these two activities are independent after we have the script and prompt
        audio_subs_future = workflow.execute_activity(
            activities.generate_audio_and_subs,
            script_text,
            start_to_close_timeout=timedelta(minutes=15),
            retry_policy=default_retry_policy
        )
        
        video_bg_future = workflow.execute_activity(
            activities.generate_video_bg,
            bg_prompt,
            start_to_close_timeout=timedelta(minutes=30), # Generování videa může trvat i 20 minut
            retry_policy=video_bg_retry_policy
        )
        
        # Await both parallel activities
        # Note: Temporalio supports asyncio.gather for parallel activities natively
        audio_subs_result, video_segment_path = await asyncio.gather(
            audio_subs_future,
            video_bg_future
        )

        audio_path = audio_subs_result["audio_path"]
        ass_path = audio_subs_result["ass_path"]

        # 4. Compose final video
        final_video_path = await workflow.execute_activity(
            activities.compose_final_video,
            args=[[video_segment_path], audio_path, ass_path],
            start_to_close_timeout=timedelta(minutes=15),
            retry_policy=default_retry_policy
        )

        # 5. Upload to YouTube
        title = f"Mindblowing {topic} fact! 🤯🔥 #shorts #facts"
        description = f"Did you know this about {topic}?\n\n#shortsvideo #amazingfacts #AI"
        
        youtube_url = await workflow.execute_activity(
            activities.upload_to_youtube,
            args=[final_video_path, title, description, video_id],
            start_to_close_timeout=timedelta(minutes=15),
            retry_policy=default_retry_policy
        )

        return {
            "status": "COMPLETED",
            "video_id": video_id,
            "topic": topic,
            "youtube_url": youtube_url
        }

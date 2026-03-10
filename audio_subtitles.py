import asyncio
import logging
from typing import Any, Dict, List

import edge_tts
from faster_whisper import WhisperModel

# Configure a basic logger
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)


async def generate_audio(
    text: str,
    output_path: str,
    voice: str = "en-US-ChristopherNeural"
) -> str:
    """
    Generate an MP3 audio file from text using edge-tts.
    
    Args:
        text (str): The text to be spoken.
        output_path (str): The path where the MP3 will be saved.
        voice (str): The voice model to use. Defaults to 'en-US-ChristopherNeural'.
        
    Returns:
        str: The path to the generated output MP3.
    """
    logger.info(f"Generating audio for text (length: {len(text)}) using voice: {voice}")
    communicate = edge_tts.Communicate(text, voice)
    await communicate.save(output_path)
    logger.info(f"Audio successfully saved to {output_path}")
    return output_path


def extract_word_timestamps(audio_path: str) -> List[Dict[str, Any]]:
    """
    Extract word-level timestamps from an audio file using faster-whisper.
    
    Args:
        audio_path (str): Path to the audio file.
        
    Returns:
        List[Dict[str, Any]]: A list of dictionaries containing 'word', 'start', and 'end'.
    """
    logger.info(f"Extracting timestamps from {audio_path} using faster-whisper 'base' model.")
    # Initialize the Whisper model size 'base'
    model = WhisperModel("base", device="cpu", compute_type="int8")
    
    # Transcribe with word-level timestamps enabled
    segments, _ = model.transcribe(audio_path, word_timestamps=True)
    
    word_timestamps = []
    for segment in segments:
        for word in segment.words:
            word_timestamps.append({
                "word": word.word.strip(),
                "start": word.start,
                "end": word.end
            })
            
    logger.info(f"Extracted {len(word_timestamps)} words with timestamps.")
    return word_timestamps


def format_ass_time(seconds: float) -> str:
    """Format seconds into Advanced SubStation Alpha (ASS) timestamp: H:MM:SS.cs"""
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    cs = int(round((seconds % 1) * 100))
    if cs == 100:
        cs = 0
        s += 1
        if s == 60:
            s = 0
            m += 1
            if m == 60:
                m = 0
                h += 1
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def generate_ass_subtitles(
    word_timestamps: List[Dict[str, Any]],
    output_path: str,
    words_per_chunk: int = 4
) -> str:
    """
    Generate an .ass subtitle file with dynamic highlighting (current word in yellow).
    
    Args:
        word_timestamps (List[Dict[str, Any]]): Extracted word timestamps.
        output_path (str): The path to save the .ass file.
        words_per_chunk (int): Number of words to display on screen at a time.
        
    Returns:
        str: The path to the generated .ass file.
    """
    logger.info(f"Generating ASS subtitles to {output_path}")
    
    # ASS Header with 1080x1920 vertical resolution
    ass_header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        "PlayResX: 1080\n"
        "PlayResY: 1920\n"
        "WrapStyle: 1\n"
        "\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, "
        "Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        # Alignment 2 is bottom center, MarginV=250 places it in the lower third
        "Style: Default,Arial,72,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,"
        "1,0,0,0,100,100,0,0,1,3,2,2,30,30,250,1\n"
        "\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )

    events = []
    
    # Split words into chunks (e.g., 3-5 words)
    chunks = [word_timestamps[i:i + words_per_chunk] for i in range(0, len(word_timestamps), words_per_chunk)] # type: ignore
    
    for chunk in chunks:
        if not chunk:
            continue
            
        chunk_start = chunk[0]['start']
        chunk_end = chunk[-1]['end']
        
        # For each word in the chunk, create a dialogue line valid for that word's duration
        # During that word's duration, it is highlighted yellow: {\c&H00FFFF&}
        # The other words are white: {\c&HFFFFFF&}
        for i, target_word in enumerate(chunk):
            word_start = target_word['start']
            # Extend display duration to the next word's start to avoid visual flashing
            word_end = chunk[i+1]['start'] if i + 1 < len(chunk) else target_word['end']
            
            # Subtitle line text configuration
            text_parts = []
            for j, w in enumerate(chunk):
                word_text = w['word']
                if i == j:
                    # Highlight current word (Yellow in ASS is &H00FFFF& - BGR format)
                    text_parts.append(f"{{\\c&H00FFFF&}}{word_text}{{\\c&HFFFFFF&}}")
                else:
                    text_parts.append(word_text)
                    
            line_text = " ".join(text_parts)
            
            # Format times for this specific word's active duration
            start_fmt = format_ass_time(word_start)
            end_fmt = format_ass_time(word_end)
            
            events.append(f"Dialogue: 0,{start_fmt},{end_fmt},Default,,0,0,0,,{line_text}")

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(ass_header)
        f.write("\n".join(events) + "\n")
        
    logger.info(f"ASS subtitles generated successfully: {output_path}")
    return output_path


async def main():
    test_text = "Hello world! This is an example of dynamic subtitles generated by AI."
    test_audio_path = "test.mp3"
    test_ass_path = "test.ass"
    
    print(f"--- Starting pipeline test ---")
    print(f"Input text: '{test_text}'")
    
    # 1. Generate Audio
    print("\n[1/3] Generating audio...")
    await generate_audio(test_text, test_audio_path)
    
    # 2. Extract Timestamps
    print("\n[2/3] Extracting timestamps...")
    # Wrap synchronous method into a thread to keep event loop unblocked
    word_timestamps = await asyncio.to_thread(extract_word_timestamps, test_audio_path) # type: ignore
    print(f"Extracted {len(word_timestamps)} words.")
    
    # 3. Generate ASS
    print("\n[3/3] Generating subtitle file...")
    generate_ass_subtitles(word_timestamps, test_ass_path, words_per_chunk=4)
    
    print("\n--- Pipeline test completed ---")
    print(f"Outputs: {test_audio_path}, {test_ass_path}")

if __name__ == '__main__':
    asyncio.run(main())

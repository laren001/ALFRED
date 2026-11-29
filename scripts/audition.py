from kokoro import KPipeline
import soundfile as sf
import numpy as np

LINE = ("Good evening. Your calendar is clear until nine, "
        "two emails need your approval, and the Jira ticket has been filed. "
        "Shall I proceed, sir?")

voices = ["bm_george", "bm_fable", "bm_lewis", "bm_daniel"]
pipeline = KPipeline(lang_code="b")  # 'b' = British English

for v in voices:
    for speed in (0.9, 1.0):
        chunks = [audio for _, _, audio in pipeline(LINE, voice=v, speed=speed)]
        sf.write(f"alfred_{v}_{speed}.wav", np.concatenate(chunks), 24000)
        print("wrote", v, speed)

"""Female online TTS for the fixed, non-personalized Hindi and Telugu catalog."""
import asyncio
from collections import OrderedDict

from agent import FAQ, SLOTS
from responses import REPLIES

VOICES = {"hi": "hi-IN-SwaraNeural", "te": "te-IN-ShrutiNeural"}
_cache = OrderedDict()


def approved_text(language, text):
    """Only send existing assistant prompts (never a customer's transcript)."""
    if language not in VOICES:
        return False
    core, sep, suffix = text.partition(" [")
    if sep:
        if not suffix.endswith("]"):
            return False
        slots = suffix[:-1].split(" · ")
        if not slots or len(set(slots)) != len(slots) or not all(s in SLOTS for s in slots):
            return False
    catalog = set(REPLIES[language].values())
    if core in catalog:
        return True
    return any(
        core == item.get("translations", {}).get(language, item["answer"]) + " " + reply
        for item in FAQ for reply in catalog
    )


async def synthesize(language, text):
    if not approved_text(language, text):
        raise ValueError("Not an approved assistant prompt")
    key = (language, text)
    if key in _cache:
        _cache.move_to_end(key)
        return _cache[key]

    async def collect():
        import edge_tts

        data = bytearray()
        speaker = edge_tts.Communicate(text, VOICES[language], rate="-6%")
        async for chunk in speaker.stream():
            if chunk["type"] == "audio":
                data.extend(chunk["data"])
                if len(data) > 2_000_000:
                    raise RuntimeError("Audio too large")
        if not data:
            raise RuntimeError("Empty audio")
        return bytes(data)

    audio = await asyncio.wait_for(collect(), timeout=15)
    _cache[key] = audio
    if len(_cache) > 64:
        _cache.popitem(last=False)
    return audio

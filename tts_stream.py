"""Streaming TTS for discord.py on Python 3.11+. Requires ffmpeg on PATH."""
import asyncio
import logging
import queue
from contextlib import aclosing, closing, suppress
from weakref import WeakValueDictionary

import demoji
import discord
from discord.ext.commands import Context
from fishaudio import AsyncFishAudio
from gtts import gTTS

log = logging.getLogger(__name__)
FRAME_BYTES = 3840  # 20 ms of 48 kHz stereo signed 16-bit PCM
SILENCE = bytes(FRAME_BYTES)

START_FRAMES = 3
DEFAULT_VOICE = "7a5fad9a7eb3442ca187d6a469912921"


def _settings(pool, guild_id: int, user_id: int):
    """Run the whole transaction in one worker, releasing the pool before TTS."""
    table = f"TTS_{int(guild_id)}"
    with closing(pool.connection()) as db, closing(db.cursor()) as cur:
        cur.execute("SELECT ID FROM BANNED_USERS WHERE ID = %s", (user_id,))
        if cur.fetchone():
            return None
        cur.execute(f"""CREATE TABLE IF NOT EXISTS {table} (
            ID BIGINT PRIMARY KEY, LANGUAGE varchar(255) NOT NULL,
            MODELTYPE varchar(255) NOT NULL, MODELID varchar(255) NOT NULL
        )""")
        cur.execute(
            f"INSERT IGNORE INTO {table} (ID, LANGUAGE, MODELTYPE, MODELID) "
            "VALUES (%s, %s, %s, %s)", (user_id, "en", "gtts", DEFAULT_VOICE)
        )
        db.commit()
        cur.execute(f"SELECT MODELTYPE, LANGUAGE, MODELID FROM {table} WHERE ID=%s",
                    (user_id,))
        row = cur.fetchone()
        if not row:
            raise RuntimeError("Missing TTS settings after insert")
        return row


def _fish_text(text: str, attachments: int) -> str:
    words = []
    for word in text.split():
        if word.startswith(("https://", "http://")):
            word = ". Link."
        elif demoji.findall(word):
            word = demoji.replace_with_desc(word).replace(":", "") + " emoji"
        words.append(word)
    if attachments:
        words.append("With an attachment." if attachments == 1 else "With attachments.")
    return " ".join(words)


async def _audio(client: AsyncFishAudio, settings, text: str, attachments: int,fish_model="s3-pro-free"):
    model, language, voice_id = settings
    if model == "fishtts":
        async with await client.tts.stream(
            text=_fish_text(text, attachments), model=fish_model,
            reference_id=voice_id, format="mp3", latency="balanced",
        ) as stream:
            async for chunk in stream:
                yield chunk
    elif model == "gtts":
        # gTTS uses blocking requests. Only fetch one segment at a time.
        speech = await asyncio.to_thread(gTTS, text, lang=language, timeout=(5, 30))
        chunks = speech.stream()
        while (chunk := await asyncio.to_thread(next, chunks, None)) is not None:
            yield chunk
    else:
        raise ValueError(f"Unknown TTS model: {model!r}")


class _PCM(discord.AudioSource):
    """The event loop produces frames. Discord reads them on a separate thread."""

    def __init__(self):
        self.loop = asyncio.get_running_loop()
        self.frames = queue.SimpleQueue()
        self.space = asyncio.Semaphore(50)  # at most one second in this queue

    async def put(self, frame: bytes):
        await self.space.acquire()
        self.frames.put(frame)

    def read(self) -> bytes:
        try:
            frame = self.frames.get_nowait()
        except queue.Empty:
            return SILENCE  # temporary network gap, keep the playback clock running
        self.loop.call_soon_threadsafe(self.space.release)
        return frame  # only an explicit b"" ends playback


async def _feed(stdin, chunks):
    try:
        async with aclosing(chunks):
            async for chunk in chunks:
                stdin.write(chunk)
                await stdin.drain()
    finally:
        stdin.close()


async def _decode(proc, source, start):
    count = 0
    while True:
        try:
            frame = await proc.stdout.readexactly(FRAME_BYTES)
        except asyncio.IncompleteReadError as end:
            if end.partial:
                await source.put(end.partial.ljust(FRAME_BYTES, b"\0"))
                count += 1
            break
        await source.put(frame)
        count += 1
        if count == START_FRAMES:
            await start()
    status = await proc.wait()
    if status or not count:
        raise RuntimeError(f"FFmpeg returned {status} after {count} frames")
    if count < START_FRAMES:
        await start()
    await source.put(b"")


async def _play(vc, chunks, finished, allowed):
    source = _PCM()
    loop = asyncio.get_running_loop()

    def complete(error=None):
        if not finished.done():
            finished.set_result(error)

    async def start():
        # Another command (e.g. music) may have started while waiting for audio.
        while vc.is_connected() and (vc.is_playing() or vc.is_paused()):
            await asyncio.sleep(0.1)
        if finished.done() or not vc.is_connected() or not allowed():
            complete()
            return
        vc.play(source, after=lambda error: loop.call_soon_threadsafe(complete, error))

    proc = await asyncio.create_subprocess_exec(
        "ffmpeg", "-hide_banner", "-loglevel", "error",
        "-f", "mp3", "-probesize", "2048", "-analyzeduration", "0", "-i", "pipe:0",
        "-vn", "-ac", "2", "-ar", "48000", "-f", "s16le", "-flush_packets", "1", "pipe:1",
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
    )
    try:
        async with asyncio.TaskGroup() as group:
            writer = group.create_task(_feed(proc.stdin, chunks))
            reader = group.create_task(_decode(proc, source, start))
            error = await finished
            # Also handles vc.stop() while the HTTP response is still arriving.
            writer.cancel()
            reader.cancel()
            if error:
                raise error
    finally:
        if vc.source is source:
            vc.stop()
        proc.stdin.close()
        if proc.returncode is None:
            with suppress(ProcessLookupError):
                proc.kill()
        # Drain the pipe so a paused stdout transport cannot prevent wait().
        await proc.stdout.read()
        await proc.wait()


class TTSPlayer:
    def __init__(self, client: AsyncFishAudio, dbpool):
        self.client = client
        self.dbpool = dbpool
        self._locks = WeakValueDictionary()
        self._active = {}

    def stop(self, guild_id: int):
        """Cancel even a request that hasn't reached vc.play() yet."""
        finished = self._active.get(guild_id)
        if finished is not None and not finished.done():
            finished.set_result(None)

    async def speak(self, ctx: Context, text: str,current_model: str):
        vc = ctx.voice_client
        if not vc or not vc.is_connected():
            return await ctx.reply("Bot is currently not in voice chat. (use /join)")
        guild_id = ctx.guild.id
        channel = vc.channel
        # asyncio.Lock serves waiters FIFO. Separate guilds can speak concurrently.
        lock = self._locks.setdefault(guild_id, asyncio.Lock())
        async with lock:
            if ctx.voice_client is not vc or vc.channel != channel or not vc.is_connected():
                return
            finished = self._active[guild_id] = asyncio.get_running_loop().create_future()
            try:
                settings = await asyncio.to_thread(
                    _settings, self.dbpool, guild_id, ctx.author.id
                )
                if settings is None:
                    return await ctx.send(f"you are banned from using tts <@{ctx.author.id}>")

                def allowed():
                    if ctx.voice_client is not vc or vc.channel != channel:
                        return False
                    # Preserve the original same-channel rule for Google TTS only.
                    voice = ctx.author.voice
                    return settings[0] == "fishtts" or (voice and voice.channel == channel)

                while vc.is_connected() and (vc.is_playing() or vc.is_paused()):
                    if finished.done():
                        return
                    await asyncio.sleep(0.1)
                if finished.done() or not vc.is_connected() or not allowed():
                    return
                chunks = _audio(self.client, settings, text, len(ctx.message.attachments),current_model)
                await _play(vc, chunks, finished, allowed)
            except Exception:
                log.exception("TTS failed in guild %s for user %s", guild_id, ctx.author.id)
                with suppress(discord.HTTPException):
                    await ctx.send("TTS playback failed. Check the bot log for details.")
            finally:
                self._active.pop(guild_id, None)

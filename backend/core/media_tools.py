import asyncio
import logging
import re
import shutil

from backend.config import BASE_DIR

logger = logging.getLogger("MediaTools")

_ffmpeg_exe = None

def get_ffmpeg_exe() -> str:
    """Resolve an ffmpeg binary: bundled backend/bin -> PATH -> imageio-ffmpeg download."""
    global _ffmpeg_exe
    if _ffmpeg_exe:
        return _ffmpeg_exe

    local = BASE_DIR / "bin" / "ffmpeg"
    if local.exists():
        _ffmpeg_exe = str(local)
    elif shutil.which("ffmpeg"):
        _ffmpeg_exe = shutil.which("ffmpeg")
    else:
        import imageio_ffmpeg
        _ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    logger.info(f"Using ffmpeg at: {_ffmpeg_exe}")
    return _ffmpeg_exe

async def get_media_duration(file_path, default: float = 5.0) -> float:
    """Return media duration in seconds.

    Prefers ffprobe when available, otherwise parses `ffmpeg -i` output so it
    works with the bundled/static ffmpeg builds that ship without ffprobe.
    """
    ffprobe = shutil.which("ffprobe")
    if ffprobe:
        cmd = [
            ffprobe, "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(file_path)
        ]
        process = await asyncio.create_subprocess_exec(
            *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        stdout, _ = await process.communicate()
        if process.returncode == 0:
            try:
                return float(stdout.decode().strip())
            except ValueError:
                pass

    # Fallback: ffmpeg prints "Duration: HH:MM:SS.cc" on stderr even when it errors
    cmd = [get_ffmpeg_exe(), "-i", str(file_path)]
    process = await asyncio.create_subprocess_exec(
        *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    _, stderr = await process.communicate()
    match = re.search(r"Duration:\s*(\d+):(\d{2}):(\d{2})\.(\d{2})", stderr.decode())
    if match:
        h, m, s, cs = (int(g) for g in match.groups())
        return h * 3600 + m * 60 + s + cs / 100.0

    logger.error(f"Could not determine duration for {file_path}; using default {default}s")
    return default

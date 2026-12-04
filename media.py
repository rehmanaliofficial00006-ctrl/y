"""FFmpeg se video file ki audio MP3 mein nikalna."""
import shutil
import subprocess
import sys
import tempfile


def find_ffmpeg():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except (ImportError, RuntimeError):
        return shutil.which("ffmpeg")


def to_mp3(source, target, stop):
    """True = ban gayi, False = user ne roka. Nakami par ValueError."""
    exe = find_ffmpeg()
    if not exe:
        raise ValueError("FFmpeg nahi mila")
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    command = [exe, "-y", "-nostdin", "-loglevel", "error", "-i", source,
               "-vn", "-codec:a", "libmp3lame", "-q:a", "2", "-f", "mp3", target]
    with tempfile.TemporaryFile() as errors:
        process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                   stderr=errors, creationflags=flags)
        while process.poll() is None:
            if stop.wait(0.2):
                process.kill()
                process.wait()
                return False
        if process.returncode:
            errors.seek(0)
            lines = errors.read().decode("utf-8", "replace").strip().splitlines()
            raise ValueError("MP3 nahi bani: " + (lines[-1] if lines else "FFmpeg error"))
    return True

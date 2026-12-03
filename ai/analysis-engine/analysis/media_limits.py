"""Input demuxers accepted by the recording decoder and its probe."""
# Local recordings only. Nested playlist/concat demuxers are not recording formats.
MEDIA_INPUT_OPTIONS = ["-protocol_whitelist", "file", "-format_whitelist",
                       "mov,matroska,webm,mp3,wav,ogg,aac,flac,aiff"]


if __name__ == "__main__":
    import os
    import resource
    import sys

    # Inside a fresh child (the API is multithreaded); exec keeps the timeout's PID.
    file_bytes = int(sys.argv[1])
    resource.setrlimit(resource.RLIMIT_FSIZE, (file_bytes, file_bytes))
    if sys.platform.startswith("linux"):
        memory_bytes = 1536 * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_AS, (memory_bytes, memory_bytes))
    os.execvp("ffmpeg", ["ffmpeg", *sys.argv[2:]])

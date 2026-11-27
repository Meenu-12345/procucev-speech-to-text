import av


class AudioProcessor:
    """Convert incoming WebRTC audio frames to mono 16 kHz signed PCM."""

    def __init__(self):
        self._resampler = av.AudioResampler(
            format="s16",
            layout="mono",
            rate=16000,
        )

    def process_frame(self, frame: av.AudioFrame) -> bytes:
        resampled_frames = self._resampler.resample(frame)
        return b"".join(
            resampled.to_ndarray().tobytes()
            for resampled in resampled_frames
        )

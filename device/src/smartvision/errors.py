class AudioError(Exception):
    """An input or output audio device could not complete the operation."""


class SpeechError(Exception):
    """A local recognition or synthesis adapter could not complete the operation."""

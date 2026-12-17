"""Stand-in for DeepSpeed, used only by the Resemble Enhance runner where DeepSpeed isn't installed (it doesn't
build on Windows). Resemble Enhance imports these names at load time for training; inference never calls them."""


class DeepSpeedConfig:
    def __init__(self, *a, **k):
        raise RuntimeError("DeepSpeed isn't installed: training isn't available, inference is")


def init_distributed(*a, **k):
    raise RuntimeError("DeepSpeed isn't installed")

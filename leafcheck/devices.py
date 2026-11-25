"""Select the PyTorch device for training and prediction."""

DEVICE_LABELS = {"cpu": "CPU", "cuda": "GPU (CUDA)"}
CUDA_UNAVAILABLE = "CUDA GPU를 사용할 수 없습니다. NVIDIA 드라이버와 CUDA 지원 PyTorch를 확인하세요."


class DeviceUnavailableError(ValueError):
    """An explicitly requested accelerator is unavailable."""


def cuda_available():
    import torch

    return torch.cuda.is_available()


def cuda_device_name():
    import torch

    if cuda_available():
        return torch.cuda.get_device_name(torch.cuda.current_device())
    return None


def resolve_device(requested):
    import torch

    if requested == "auto":
        requested = "cuda" if cuda_available() else "cpu"
    elif requested == "cuda" and not cuda_available():
        raise DeviceUnavailableError(CUDA_UNAVAILABLE)
    if requested not in DEVICE_LABELS:
        raise ValueError(f"Unknown execution device: {requested}")
    return torch.device(requested)

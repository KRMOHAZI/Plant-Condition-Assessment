"""Run the desktop CNN's forward inference with Windows DirectML."""

import ctypes
import os
from dataclasses import dataclass
from functools import lru_cache
from io import BytesIO
from uuid import UUID

from leafcheck.devices import DeviceUnavailableError

DIRECTML_UNAVAILABLE = "DirectML GPU에서 분석할 수 없습니다. 그래픽 드라이버를 확인하거나 CPU를 선택하세요."


@dataclass(frozen=True)
class Adapter:
    index: int
    name: str
    dedicated_memory: int


class AdapterDescription(ctypes.Structure):
    _fields_ = [
        ("description", ctypes.c_wchar * 128),
        ("vendor", ctypes.c_uint32), ("device", ctypes.c_uint32),
        ("subsystem", ctypes.c_uint32), ("revision", ctypes.c_uint32),
        ("dedicated_memory", ctypes.c_size_t), ("system_memory", ctypes.c_size_t),
        ("shared_memory", ctypes.c_size_t), ("luid", ctypes.c_uint32 * 2), ("flags", ctypes.c_uint32),
    ]


def com_method(interface, index, result, *arguments):
    table = ctypes.cast(interface, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    return ctypes.WINFUNCTYPE(result, ctypes.c_void_p, *arguments)(table[index])


def adapters():
    if os.name != "nt":
        return []
    dxgi = ctypes.WinDLL("dxgi.dll", winmode=0x800)
    d3d12 = ctypes.WinDLL("d3d12.dll", winmode=0x800)
    dxgi.CreateDXGIFactory1.argtypes = [ctypes.c_char_p, ctypes.POINTER(ctypes.c_void_p)]
    dxgi.CreateDXGIFactory1.restype = ctypes.c_long
    d3d12.D3D12CreateDevice.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_char_p, ctypes.c_void_p]
    d3d12.D3D12CreateDevice.restype = ctypes.c_long
    factory_id = UUID("770aae78-f26f-4dba-a829-253c83d1b387").bytes_le
    device_id = UUID("189819f1-1db6-4b57-be54-1821339b85f7").bytes_le
    factory = ctypes.c_void_p()
    if dxgi.CreateDXGIFactory1(factory_id, ctypes.byref(factory)) < 0:
        return []
    try:
        enum_adapter = com_method(factory, 12, ctypes.c_long, ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p))
        found = []
        for index in range(32):
            adapter = ctypes.c_void_p()
            if enum_adapter(factory, index, ctypes.byref(adapter)) < 0:
                break
            try:
                description = AdapterDescription()
                get_description = com_method(adapter, 10, ctypes.c_long, ctypes.POINTER(AdapterDescription))
                if get_description(adapter, ctypes.byref(description)) < 0 or description.flags & 2:
                    continue
                # A null result pointer checks D3D12 support without creating a device.
                if d3d12.D3D12CreateDevice(adapter, 0xB000, device_id, None) >= 0:
                    found.append(Adapter(index, description.description, description.dedicated_memory))
            finally:
                com_method(adapter, 2, ctypes.c_ulong)(adapter)
        return found
    finally:
        com_method(factory, 2, ctypes.c_ulong)(factory)


@lru_cache(maxsize=1)
def preferred_adapter():
    try:
        available = adapters()
        if available:
            import onnxruntime

            if "DmlExecutionProvider" in onnxruntime.get_available_providers():
                return max(available, key=lambda adapter: adapter.dedicated_memory)
    except (OSError, ImportError, AttributeError):
        pass
    return None


def export_network(model):
    import torch

    from leafcheck.desktop_model import BEFORE_LAST_POOL, SIZE

    class Network(torch.nn.Module):
        def __init__(self, model):
            super().__init__()
            self.features = model[:BEFORE_LAST_POOL]
            self.head = model[BEFORE_LAST_POOL:]

        def forward(self, images):
            maps = self.features(images)
            return self.head(maps), maps

    buffer = BytesIO()
    torch.onnx.export(Network(model).eval(), torch.zeros(1, 3, SIZE, SIZE), buffer, dynamo=False,
                      input_names=["image"], output_names=["logits", "maps"], opset_version=17)
    return buffer.getvalue()


class DirectMLPredictor:
    def __init__(self, model, adapter):
        import onnxruntime as ort

        options = ort.SessionOptions()
        options.enable_mem_pattern = False
        options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        options.add_session_config_entry("session.disable_cpu_ep_fallback", "1")
        try:
            self.session = ort.InferenceSession(export_network(model), options,
                                                providers=[("DmlExecutionProvider", {"device_id": adapter.index})])
        except Exception as error:
            raise DeviceUnavailableError(DIRECTML_UNAVAILABLE) from error
        if "DmlExecutionProvider" not in self.session.get_providers():
            raise DeviceUnavailableError(DIRECTML_UNAVAILABLE)
        self.session.disable_fallback()

    def predict(self, model, labels, image, *, selected_plant=None):
        import torch

        from leafcheck.desktop_model import model_input, predictions_and_box

        try:
            logits, maps = self.session.run(None, {"image": model_input(image).unsqueeze(0).contiguous().numpy()})
        except Exception as error:
            raise DeviceUnavailableError(DIRECTML_UNAVAILABLE) from error
        return predictions_and_box(model, labels, torch.from_numpy(logits), torch.from_numpy(maps), image.size,
                                   selected_plant=selected_plant)

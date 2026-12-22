"""Local RGB crop worker for the C.7 shadow reader. No desktop access."""
import json
import os
import sys
import time

import torch
from PIL import Image
from torchvision.transforms.functional import to_tensor
from review_health_c45 import ROOT, load_model


def send(**values):
    print(json.dumps(values, allow_nan=False), flush=True)


@torch.inference_mode()
def main(device):
    torch.set_num_threads(2)
    model = load_model("health-c45", ROOT/"versions/health-c45").to(device)
    gpu = device == "cuda"
    for _ in range(8):
        model.predict(torch.zeros((1,3,192,128), device=device))
    if gpu:
        torch.cuda.synchronize()
        torch.cuda.reset_peak_memory_stats()
    send(device=device, pid=os.getpid(), gpu=torch.cuda.get_device_name() if gpu else None,
         torch=str(torch.__version__))
    while True:
        raw = sys.stdin.buffer.read(200*300*3)
        if not raw:
            return
        start = time.perf_counter()
        crop = Image.frombytes("RGB", (200,300), raw)
        image = crop.resize((128,192), Image.Resampling.LANCZOS)
        tensor = to_tensor(image)[None]*2-1
        before = time.perf_counter()
        pred, confidence = model.predict(tensor.to(device))
        # Reading the result forces completion of the CUDA stream.
        value, conf = pred.item(), confidence.item()
        end = time.perf_counter()
        send(value=value, confidence=conf, predict_ms=(end-before)*1000,
             worker_ms=(end-start)*1000,
             allocated_peak=torch.cuda.max_memory_allocated() if gpu else 0,
             reserved_peak=torch.cuda.max_memory_reserved() if gpu else 0)


if __name__ == "__main__":
    main(sys.argv[1])

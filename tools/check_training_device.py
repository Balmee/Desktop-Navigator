"""Check forward, backward, update and inference without loading gameplay data."""
import json
import platform
from datetime import datetime
from pathlib import Path

import torch
from torch import nn


def exercise(device):
    torch.manual_seed(43)
    model = nn.Sequential(nn.Conv2d(3, 8, 3), nn.ReLU(), nn.AdaptiveAvgPool2d(1),
                          nn.Flatten(), nn.Linear(8, 1)).to(device)
    optimizer = torch.optim.SGD(model.parameters(), lr=.01)
    inputs = torch.rand(4, 3, 64, 64, device=device)
    labels = torch.rand(4, 1, device=device)
    before = model[0].weight.detach().clone()
    loss = nn.functional.mse_loss(model(inputs), labels)
    loss.backward()
    optimizer.step()
    model.eval()
    with torch.inference_mode():
        predictions = model(inputs)
    if torch.equal(before, model[0].weight) or not torch.isfinite(predictions).all():
        raise RuntimeError('Invalid training or inference result')
    return dict(device=device, loss=loss.item(), samples=len(inputs),
                name=torch.cuda.get_device_name(0) if device=='cuda' else platform.machine())


if __name__ == '__main__':
    report = dict(python=platform.python_version(), torch=torch.__version__, cuda=torch.version.cuda,
                  tests=[exercise('cpu')], torchvision=None)
    if torch.cuda.is_available():
        report['tests'].append(exercise('cuda'))
    try:
        import torchvision
    except ModuleNotFoundError as exc:
        if exc.name != 'torchvision':
            raise
    else:
        report['torchvision'] = torchvision.__version__
        for test in report['tests']:
            boxes = torch.tensor([[0.,0.,1.,1.]],device=test['device'])
            torchvision.ops.nms(boxes, boxes[:,2], .5)
            test['nms'] = True
    path = Path('data/validation/perception') / datetime.now().strftime('device-%Y%m%d-%H%M%S.json')
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(report,indent=2))
    print(path, report)

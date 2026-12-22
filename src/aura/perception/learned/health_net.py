"""Offline 1080p health prototype. Input is the normalized 128x192 HUD crop."""
import torch
from .sequence import HealthSequence
from torch import nn
from torch.nn import functional as F


class HealthNet(nn.Module):
    def __init__(self, register_bar=True):
        super().__init__()
        self.register_bar = register_bar
        # Sample an interior strip from the foot to the top of the slanted bar.
        # Include the left outline for the visibility branch.
        height = (torch.arange(128) + .5) / 128
        self.register_buffer("height", height)
        offsets = torch.linspace(-1.6, .7, 24)
        x = 116 - height[:, None]*62 + offsets*(10 + height[:, None]*16)
        y = 287 - height[:, None]*235 - offsets*(2 + height[:, None]*6)
        self.register_buffer("grid", torch.stack((x/100-1, y/150-1), dim=-1))
        # Combat animation enlarges the bar and shifts its left edge.
        # Probe both possible outlines on the same RGB crop.
        y_probe = torch.linspace(72, 270, 64)[:, None]
        x_probe = .366*y_probe + torch.tensor([1., 15.])[None, :]
        probe = torch.stack((x_probe/100-1, y_probe.expand_as(x_probe)/150-1), -1)
        self.register_buffer("probe", probe, persistent=False)
        inks = torch.tensor([[21.,36.,4.], [191.,52.,6.]])/127.5-1
        self.register_buffer("inks", inks, persistent=False)
        self.fill = nn.Sequential(
            nn.Conv1d(3, 16, 5, padding=2), nn.SiLU(),
            nn.Conv1d(16, 16, 5, padding=2), nn.SiLU(),
            nn.Conv1d(16, 1, 1))
        self.presence = nn.Sequential(
            nn.Conv2d(3, 12, 3, padding=1), nn.SiLU(),
            nn.AvgPool2d((4, 2)), nn.Conv2d(12, 16, 3, padding=1), nn.SiLU(),
            nn.AdaptiveAvgPool2d((4, 4)), nn.Flatten(), nn.Linear(256, 1))

    def registration(self, image):
        samples = F.grid_sample(image, self.probe.expand(len(image), -1, -1, -1),
                                align_corners=False).permute(0,2,3,1)
        distance = (samples.unsqueeze(-2)-self.inks).abs().amax(-1).amin(-1)
        support = (distance < .18).float().mean(1)
        score, index = support.max(1)
        grid = self.grid.expand(len(image), -1, -1, -1)
        enlarged = grid*1.25 - .25*self.grid[0, 16] + self.grid.new_tensor([.14, -.04])
        return torch.where(index[:,None,None,None].bool(), enlarged, grid), score

    def forward(self, image):
        grid, support = self.registration(image)
        if not self.register_bar:
            grid = self.grid.expand(len(image), -1, -1, -1)
        strip = F.grid_sample(image, grid, align_corners=False, padding_mode="border")
        logits = self.fill(strip[:, :, :, 10:18].mean(-1)).squeeze(1)
        presence = self.presence(strip).flatten()
        if self.register_bar and not self.training:
            presence = torch.where(support >= .55, presence, -20.)
        return logits, presence

    def predict(self, image):
        logits, visibility = self(image)
        # A physical fill has one boundary. Maximise likelihood over all
        # bottom-anchored prefixes, including empty and completely full.
        prefix = F.pad(logits.cumsum(1), (1, 0))
        fraction = prefix.argmax(1).float() / logits.shape[1]
        return fraction, visibility.sigmoid()


class OutlineHealthNet(HealthNet):
    """Offline 1080p model with edge registration and finer fill sampling."""
    def __init__(self):
        super().__init__()
        self.height = (torch.arange(256) + .5) / 256
        t = self.height[:, None]
        offsets = torch.linspace(-1.6, .7, 24)
        # Near full HP the regen caption covers the left of the bar. Bend
        # the sample path into the exposed tip along the angled fill line.
        tip = ((t-.80)/.12).clamp(0., 1.)
        x = 116 - t*56 + offsets*(10 + t*13)
        x = x*(1-tip) + (84 + offsets*6)*tip
        y = 289 - t*250 - (x-(116-t*56))*.30
        self.grid = torch.stack((x/100-1, y/150-1), dim=-1)
        shifts = torch.tensor([[0., 0.], [-.11, 0.], [.17, 0.]])
        probes = self.probe.unsqueeze(2) + shifts
        self.register_buffer("edges", probes.flatten(1, 2))
        self.register_buffer("shift", torch.tensor([.14, -.04]))
        self.presence[0] = nn.Conv2d(4, 12, 3, padding=1)

    def registration(self, image):
        samples = F.grid_sample(image, self.edges.expand(len(image), -1, -1, -1),
                                align_corners=False).permute(0, 2, 3, 1)
        center, outside, inside = samples.unflatten(2, (2, 3)).unbind(3)
        distance = (center.unsqueeze(-2)-self.inks).abs().amax(-1).amin(-1)
        contrast = (center-outside).abs().amax(-1) + (center-inside).abs().amax(-1)
        support = ((distance < .21) & (contrast > .35)).float().mean(1)
        score, index = support.max(1)
        enlarged = self.grid*1.25 - .25*self.grid[0, 16] + self.shift
        grid = torch.where(index[:, None, None, None].bool(), enlarged, self.grid)
        return grid, score

    def forward(self, image):
        grid, support = self.registration(image)
        strip = F.grid_sample(image, grid, align_corners=False, padding_mode="border")
        interior = strip[:, :, :, 10:18]
        # The weakest colour channel separates white HP from both the red
        # damage overlay and green healing animation.
        pale = interior.amin(1).mean(-1)
        features = torch.stack((pale, pale.square(), F.relu(pale)), 1)
        logits = self.fill(features).squeeze(1)
        # Supply outline evidence directly so the classifier can distinguish
        # critical red borders from red scenery even with few death sequences.
        visibility = self.presence(torch.cat(
            [strip, support[:, None, None, None].expand_as(strip[:, :1])], dim=1)).flatten()
        if not self.training:
            visibility = torch.where(support >= .30, visibility, -20.)
        return logits, visibility

    def predict(self, image):
        fraction, confidence = super().predict(image)
        # On a critical hit the red frame can expand past the crop bottom.
        # Only extrapolate when both outline segments and the pale fill at
        # the crop boundary are visible. The estimate is still provisional.
        r, g, b = image.unbind(1)
        red = ((r > .12) & (g < -.35) & (b < -.50)).float()
        def coverage(y, x):
            return red[:, y, x].mean((1, 2))
        upper = coverage(slice(0, 45), slice(0, 36))
        lower = coverage(slice(148, 185), slice(86, 96))
        base = image[:, :, -3:, 75:87].amin(1).mean((1, 2))
        expanded = (upper > .15) & (lower > .15) & (base > .0) & (fraction < .2)
        # Recover the visible start of the white segment along the enlarged
        # centreline, then measure against the 1.25x bar height.
        t = self.height
        grid = torch.stack(((130-65*t)/100-1, (325-312*t)/150-1), -1)
        strip = F.grid_sample(image, grid[None,:,None,:].expand(len(image),-1,-1,-1),
                              padding_mode="border", align_corners=False)
        pale = strip.amin(1).squeeze(-1)
        features = torch.stack((pale, pale.square(), F.relu(pale)), 1)
        logits = self.fill(features).squeeze(1)
        estimate = F.pad(logits.cumsum(1), (1, 0)).argmax(1).float()/len(t)
        return torch.where(expanded & (estimate <= .25), estimate, fraction), confidence

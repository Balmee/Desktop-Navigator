"""CPU checks for the offline HUD model and its training masks."""
import sys
import unittest
from pathlib import Path

import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from train_health import HealthNet, objective, evaluate
from aura.perception.learned.health_net import HealthSequence, OutlineHealthNet


class ModelTests(unittest.TestCase):
    def setUp(self):
        torch.set_num_threads(2)
        self.net = HealthNet()
        self.images = torch.zeros(2, 3, 192, 128)

    def test_blank_rejected(self):
        self.net.eval()
        fraction, confidence = self.net.predict(self.images)
        self.assertTrue(((fraction >= 0) & (fraction <= 1)).all())
        self.assertTrue((confidence < .5).all())

    def test_solid_outline_colours_are_not_a_bar(self):
        net = OutlineHealthNet().eval()
        images = net.inks[:, :, None, None].expand(-1, -1, 192, 128)
        fraction, confidence = net.predict(images)
        self.assertTrue((confidence < .5).all())
        self.assertTrue(((fraction >= 0) & (fraction <= 1)).all())

    def test_respawn_ramp_and_stable_low(self):
        for second, expected in [(.75, None), (.12, .12)]:
            stream = HealthSequence()
            for _ in range(3):
                self.assertIsNone(stream.update(.85, .1))
            self.assertIsNone(stream.update(.10, .9))
            self.assertEqual(stream.update(second, .9), expected)
            self.assertEqual(stream.update(.9, .9), .9)

    def test_short_absence_and_invalid_inputs(self):
        stream = HealthSequence()
        self.assertIsNone(stream.update(float("nan"), 1.))
        self.assertIsNone(stream.update(.2, -1.))
        self.assertEqual(stream.update(0., .9), 0.)

    def test_unknown_labels_do_not_train(self):
        valid = torch.tensor([False, False])
        loss = objective(self.net, self.images, torch.ones(2), valid, torch.zeros(2), valid)
        loss.backward()
        self.assertEqual(loss.item(), 0.)
        self.assertTrue(all(torch.count_nonzero(p.grad) == 0 for p in self.net.parameters()))

    def test_absent_labels_mask_fraction_only(self):
        valid = torch.tensor([False, False])
        loss = objective(self.net, self.images, torch.ones(2), valid, torch.zeros(2), ~valid)
        loss.backward()
        self.assertEqual(self.net.fill[-1].bias.grad.item(), 0.)
        self.assertGreater(self.net.presence[-1].bias.grad.item(), 0.)

    def test_abstention_is_not_a_correct_fraction(self):
        data = dict(image=self.images, visible=torch.tensor([1.,0.]),
                    fraction_valid=torch.tensor([True,False]), fraction=torch.tensor([.5,0.]),
                    visibility_valid=torch.tensor([True,True]))
        metrics = evaluate(self.net, data)
        self.assertEqual(metrics["missed"], 1)
        self.assertIsNone(metrics["mae_pp"])


if __name__ == "__main__":
    unittest.main()

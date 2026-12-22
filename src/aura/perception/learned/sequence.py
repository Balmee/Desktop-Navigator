class HealthSequence:
    """One instance per chronological stream. Reset on focus or session change."""
    def __init__(self):
        self.missing = 0
        self.partial = None

    def update(self, fraction, confidence):
        if not (0 <= fraction <= 1 and .5 <= confidence <= 1):
            self.missing += 1
            self.partial = None
            return None
        returned = self.missing >= 3
        rising = self.partial is not None and fraction > self.partial + .15
        self.missing = 0
        self.partial = fraction if returned and fraction < .95 else None
        if (returned or rising) and fraction < .95:
            return None
        return fraction

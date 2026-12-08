import re

class WakeGate:
    """Local transcript activation; one request per wake, or separate wake then request."""
    def __init__(self, timeout=10):
        self.timeout=timeout
        self.until=-1
    def accept(self,text,now):
        match=re.match(r'^\s*hey[\s,!.]+(?:aura|ora|aurah)\b[\s,!.?:;-]*',text,re.I)
        if match:
            self.until=-1
            rest=text[match.end():].strip()
            if rest:return rest,'request'
            self.until=now+self.timeout
            return '', 'activated'
        if now<=self.until:
            self.until=-1
            return text.strip(),'request'
        return '', 'ignored_no_wake'

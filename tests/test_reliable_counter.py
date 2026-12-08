import sys,unittest
from pathlib import Path
from types import SimpleNamespace as NS
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from aura.voice.conversation import Conversation
class Coach:
    router=NS(resolver=NS(rows={'hero':[(NS(name=n),()) for n in ('Victor','Haze','Vindicta','Infernus')]}))
    def ask(self,q,snapshot):
        return dict(success=True,text='test',recommendations=[],facts={f.field:f.value for f in snapshot.facts})
class Tests(unittest.TestCase):
    def test_context(self):
        c=Conversation(Coach(),'Infernus')
        c.ask('How do I counter Haze?')
        r=c.ask('I have 1600 souls. What should I buy against Victa?')
        self.assertEqual(r['facts']['opponent_heroes'],('Victor',))
        self.assertEqual(r['facts']['available_souls'],1600)
        self.assertEqual(c.ask('What should I buy against Wulco?')['mode'],'clarification')
        self.assertNotIn('opponent_heroes',c.facts)
        self.assertEqual(c.ask("I'm playing as Vindicta now.")['mode'],'identity_update')
        self.assertEqual(c.ask('How do I stop Victor from flying?')['facts']['player_hero'],'Vindicta')
if __name__=='__main__':unittest.main()

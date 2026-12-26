"""4.4E safeguards for source, identity, stale credit and buying dialogue."""
from unittest import TestCase
from unittest.mock import Mock
from PIL import Image
from aura.perception.equipment import EquipmentReader
from aura.perception.inventory_history import InventoryHistory
from aura.perception.view_state import ViewDetector
from aura.knowledge.purchase_plan import catalogue
from run_fast_voice_b import create_coach, Conversation


def item(name,slot=0,role='self',hero='The Doorman',source='hud',age=0):
    return dict(item=name,slot=slot,hero=hero,role=role,score=.99,source=source,age_seconds=age)


class HistoryTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.coach = create_coach()
        cls.coach.client = Mock()
        cls.shop = catalogue(cls.coach.router.retriever)

    def setUp(self):
        self.track = InventoryHistory('The Doorman',self.shop)
        self.conv = Conversation(self.coach,'The Doorman')
        self.view = dict(available=True,match_seconds=1000)
        self.conv.live = Mock()
        self.conv.live.context.side_effect = lambda snapshot:(snapshot,self.view,1)

    def update(self,rows,now,view='player',seconds=None):
        items,info = self.track.update(rows,now,view,seconds)
        self.view.update(equipment=items,inventory=info)
        return [r['item'] for r in items]

    def ask(self,q):
        reply = self.conv.ask(q)
        self.assertTrue(reply['success'],reply.get('error'))
        self.conv.commit(reply)
        return reply

    def test_unsupported(self):
        detector = ViewDetector()
        self.assertEqual(detector.classify(None,True),'unavailable')
        self.assertEqual(detector.classify(Image.new('RGB',(1280,720)),True),'unknown')
        self.assertEqual(detector.classify(Image.new('RGB',(1920,1080)),False),'unknown')

    def test_camera_change_requires_two_new_samples(self):
        reader = EquipmentReader('The Doorman')
        reader.library = Mock()
        reader.library.match.return_value = ('Cold Front',.95)
        frame = Image.new('RGB',(1920,1080))
        reader.observe(frame,False,1,1,'player')
        reader.observe(frame,False,1.1,2,'spectator')
        reader.observe(frame,False,1.6,3,'player')
        self.assertFalse(reader.snapshot(1.6))
        reader.observe(frame,False,2.1,4,'player')
        self.assertTrue(reader.snapshot(2.1))
        reader.observe(frame,False,2.2,5,'dead')
        self.assertFalse(reader.snapshot(2.2))

    def test_short_tab_transition(self):
        from pathlib import Path
        folder = next(Path('data/perception/raw').glob('533c*'),None)
        if not folder:
            self.skipTest('requires Seven inventory recording')
        reader = EquipmentReader('Seven','data/perception/board-v3.json')
        with Image.open(folder/'000011.webp') as frame:
            reader.observe(frame,False,0,1,'player')
            reader.observe(frame,False,.5,2,'player')
        with Image.open(folder/'000016.webp') as frame:
            reader.observe(frame,True,.6,3,'scoreboard')
            self.assertFalse(reader.snapshot(.6))
        with Image.open(folder/'000017.webp') as frame:
            reader.observe(frame,True,.8,4,'scoreboard')
            self.assertEqual({r['role'] for r in reader.snapshot(.8)},{'ally','enemy','self'})

    def test_unknown_never_replaces_player(self):
        self.update([item('Tankbuster')],1)
        for i,label in enumerate(['dead','spectator','unknown','scoreboard'],2):
            self.assertEqual(self.update([item('Stalker')],i,label),[])
            self.assertEqual(set(self.track.seen),{'Tankbuster'})
        self.assertEqual(self.update([item('Extra Charge',source='tab')],7,'spectator'),['Extra Charge'])
        self.assertEqual(self.update([item('Healbane')],9,'shop'),['Healbane'])

    def test_missing_is_neither_sale_nor_credit(self):
        self.update([item('Tankbuster'),item('Improved Spirit',1)],1)
        self.update([],56)
        answer=self.ask('Should I buy Tankbuster?')
        self.assertFalse(answer['recommendations'])
        self.assertIn('earlier',answer['text'])
        reply=self.ask('Should I buy Boundless Spirit?')
        self.assertIn('4800',reply['text'])
        self.assertIn('if you still',reply['text'])
        self.assertFalse(reply['recommendations'])
        self.assertIn('4800',self.ask('Yes.')['text'])
        self.update([],200)
        self.assertFalse(self.track.seen)

    def test_sale_followed_by_repurchase(self):
        self.update([item('Healbane')],1)
        self.update([],5)
        self.ask('I sold Healbane.')
        self.assertEqual(self.ask('I have 1600 souls. Should I buy Healbane?')['plan']['action'],'buy')
        self.ask('I bought Healbane.')
        self.assertFalse(self.ask('Should I buy Healbane?')['recommendations'])

    def test_upgrade_and_continuity(self):
        self.update([item('Mystic Expansion')],1,seconds=650)
        self.update([item('Greater Expansion')],3,seconds=652)
        self.assertEqual(set(self.track.seen),{'Greater Expansion'})
        self.update([],4,seconds=0)
        self.assertFalse(self.track.seen)
        self.update([item('Healbane')],10)
        self.update([],11,'unavailable')
        self.assertFalse(self.track.seen)

    def test_team_partial_and_replacement(self):
        def enemy(name,slot=0):
            return item(name,slot,'enemy','Ivy','tab')
        self.update([enemy('Extra Spirit'),enemy('Healbane',1)],1)
        self.assertCountEqual(self.update([enemy('Improved Spirit',2)],4),['Improved Spirit','Healbane'])
        self.assertCountEqual(self.update([enemy('Rapid Rounds',1)],5),['Rapid Rounds','Improved Spirit'])
        self.assertEqual(self.update([],35),[])
        self.assertFalse(self.track.seen)

    def test_ally_build_not_owned_or_targeted(self):
        names = ['Stalker','Cold Front','Torment Pulse']
        self.update([item(n,i,'ally','Calico','tab') for i,n in enumerate(names)],1)
        self.update([item(n,i) for i,n in enumerate(names)],2)
        self.assertFalse(self.track.seen)
        self.assertEqual(self.ask('How can I counter buy Calico?')['mode'],'clarification')
        self.assertFalse(self.ask('Can you see my purchases in the bottom left?')['visible_items'])

    def test_after_and_baba(self):
        self.conv.set_fact('available_souls',3900)
        self.assertEqual(self.ask('How can I stop dying to Feed the Birds from Baba?')['mode'],'ability_threat')
        counter = self.ask('Yes.')
        self.assertEqual(counter['plan']['threat'],'spirit damage')
        self.assertEqual(self.ask('What should I buy after that?')['mode'],'conditional_next')
        self.assertNotIn('owned_items',self.conv.facts)

    def test_named_team_questions(self):
        self.update([item('Mystic Shot',0,'enemy','Vyper','tab'),
                     item('Tankbuster',0,'ally','Calico','tab')],3)
        self.assertIn('Mystic Shot',self.ask('What has Viper bought?')['text'])
        self.assertIn('Calico',self.ask('Can you see what everyone has bought on our press tab?')['text'])

    def test_named_choice_without_budget(self):
        self.update([item('Healing Rite',0,'enemy','Ivy','tab')],1)
        reply = self.ask('Should I buy Mystic Expansion?')
        self.assertIn('Mystic Expansion',reply['text'])
        self.assertNotIn('Healbane',reply['text'])
        self.assertEqual(self.ask('I have 900 souls.')['plan']['name'],'Mystic Expansion')

    def test_named_damage_and_followup(self):
        self.conv.set_fact('available_souls',4300)
        reply = self.ask('Damage from Viper. What should I buy?')
        self.assertEqual(reply['counter_target'],'Vyper')
        self.assertEqual(self.ask('Weapon damage.')['plan']['threat'],'weapon damage')


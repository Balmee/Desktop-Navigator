"""Recorded HUD and scoreboard regressions, offline only."""
import json
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from PIL import Image
from run_fast_voice_b import create_coach
from aura.knowledge.context_evidence import ContextSnapshot
from aura.knowledge.tactical_context import health_band
from aura.live.session import LiveSession
from aura.perception.souls import SoulsReader
from aura.perception.minimap import MapReader

ROOT = Path('data/perception')
BEBOP = ROOT/'raw/eccf52f164cf4d7388ba11f7a67e34fb'


class PurchaseContext(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.coach = create_coach()
        cls.coach.client = Mock()
        cls.coach.client.chat.return_value = dict(done_reason='stop',message=dict(content=json.dumps(
            dict(advice='Reduce enemy healing.',references=['E1'],purchase='E1'))))

    def test_threshold(self):
        for value in (.17, .23, .2265625):
            self.assertEqual(health_band(value),'borderline')
        self.assertEqual(health_band(.15,.24),'borderline')
        self.assertEqual(health_band(None),'unknown')
        self.assertEqual(health_band(.16),'low')
        self.assertEqual(health_band(.24),'normal')

    @unittest.skipUnless(BEBOP.exists(),'requires Bebop replay')
    def test_balance_changes_selection(self):
        reader = SoulsReader()
        live = LiveSession.__new__(LiveSession)
        live.lock = threading.Lock()
        live.epoch,live.available,live.items,live.scene = 1,True,[],None
        for frame,balance in [(0,841),(9,97)]:
            with Image.open(BEBOP/f'{frame:06}.webp') as im:
                self.assertIsNone(reader.observe(im,frame))
            with Image.open(BEBOP/f'{frame+1:06}.webp') as im:
                live.souls = reader.observe(im,frame+.5)
            self.assertEqual(live.souls,balance)
            now = time.monotonic()
            obs = SimpleNamespace(monotonic_timestamp=now,frame_id=frame+1,health_detected=False,health_fraction=None)
            live.current = (obs,SimpleNamespace(health_trends=[]),None)
            snap = ContextSnapshot('s',1,now)
            context,view,_ = live.context(snap)
            result = self.coach.ask('Should I buy Monster Rounds or Knockdown?',context,live=view)
            if balance == 841:
                self.assertEqual(result['recommendations'][0]['name'],'Monster Rounds')
            else:
                self.assertEqual(result['recommendations'],[])
                self.assertIn('703 more',result['text'])
            obs.monotonic_timestamp -= 2
            self.assertFalse(live.context(snap)[0].facts)
        reader.observe(None,10)
        with Image.open(BEBOP/'000011.webp') as im:
            self.assertIsNone(reader.observe(im,10.1))

    @unittest.skipUnless(BEBOP.exists(),'requires Bebop replay')
    def test_map_continuity(self):
        reader = MapReader()
        with Image.open(BEBOP/'000143.webp') as first, Image.open(BEBOP/'000144.webp') as second:
            self.assertFalse(reader.observe(first,0))
            self.assertTrue(reader.observe(second,.4))
            self.assertFalse(reader.observe(None,.5))
            self.assertFalse(reader.observe(second,.6))
            self.assertFalse(reader.observe(second,2))

    @unittest.skipUnless(BEBOP.exists(),'requires Bebop replay')
    def test_live_clock_and_budget(self):
        from aura.perception.match_clock import MatchClock
        from aura.voice.conversation import Conversation
        clock,reader = MatchClock(),SoulsReader()
        live = LiveSession.__new__(LiveSession)
        live.lock = threading.Lock()
        live.epoch,live.available,live.items,live.scene = 1,True,[],None
        for i in (0,1):
            with Image.open(BEBOP/f'{i:06}.webp') as im:
                live.match_seconds = clock.observe(im,i*.5)
                live.souls = reader.observe(im,i*.5)
        obs = SimpleNamespace(frame_id=1,monotonic_timestamp=time.monotonic(),
                              health_detected=False,health_fraction=None)
        live.current = (obs,SimpleNamespace(health_trends=[]),None)
        conv = Conversation(self.coach,'Bebop')
        conv.live = live
        answer = conv.ask('Should I buy now or save?')
        self.assertEqual(answer['live_context']['match_seconds'],128)
        plan = answer['plan']
        self.assertEqual((plan['budget'],plan['phase'],plan['action']),(841,'early_game','buy'))
        self.assertLessEqual(plan['cost'],841)
        live.available = False
        self.assertEqual(conv.ask('Should I buy now or save?')['mode'],'clarification')

    def test_late_game_opponents(self):
        sessions = json.loads((ROOT/'equipment/late-game-builds.json').read_bytes())['sessions']
        for session,target in zip(sessions,['Haze','Seven'],strict=True):
            board = session['snapshots'][-1]['heroes']
            rows = [dict(role=row['role'],hero=hero,item=item,source='tab',score=.95,age_seconds=.1)
                    for hero,row in board.items() for item in row['items'].values()]
            result = self.coach.ask(f'What should I buy to counter {target}?',
                                    ContextSnapshot('s',1,time.monotonic()),live=dict(available=True,equipment=rows))
            evidence = result['route']['known']['counter_evidence']
            self.assertEqual(list(evidence),[target])
            if target == 'Seven':
                self.assertIn('sustain',evidence[target]['Spirit Lifesteal'])
                self.assertIn('sustain',evidence[target]['Bullet Lifesteal'])
                self.assertNotIn('sustain',evidence[target].get('Healbane',[]))

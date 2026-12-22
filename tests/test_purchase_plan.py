import json
import unittest
from pathlib import Path
from unittest.mock import Mock

from PIL import Image
from run_fast_voice_b import create_coach, Conversation
from aura.perception.match_clock import MatchClock
from aura.knowledge.purchase_plan import catalogue, quote, phase_for


class Planning(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.coach = create_coach()
        cls.coach.client = Mock()

    def setUp(self):
        self.conv = Conversation(self.coach,'Infernus')
        self.conv.live = Mock()
        self.view = dict(available=True,match_seconds=300)
        self.conv.live.context.side_effect = lambda x:(x,self.view,1)

    def ask(self,budget,text='Should I buy now or save?'):
        if budget is not None:
            self.conv.set_fact('available_souls',budget)
        answer = self.conv.ask(text)
        self.assertTrue(answer.get('success'),answer.get('error'))
        return answer

    def test_clock(self):
        self.assertEqual([phase_for(n) for n in (599,600,1199,1200)],
                         ['early_game','mid_game','mid_game','late_game'])
        reader = MatchClock()
        self.assertIsNone(reader.read(Image.new('RGB',(1920,1080))))
        self.assertIsNone(reader.read(Image.new('RGB',(1366,768))))
        reader.read = Mock(side_effect=[599,600,60,61,61,None,61])
        self.assertIsNone(reader.observe(True,0))
        self.assertEqual(reader.observe(True,.5),600)
        self.assertIsNone(reader.observe(True,1))
        self.assertIsNone(reader.observe(True,3))
        self.assertEqual(reader.observe(True,3.1),61)
        reader.observe(None,3.2)
        self.assertIsNone(reader.observe(True,3.3))

    def test_phase_and_missing(self):
        self.assertEqual(self.ask(None)['mode'],'clarification')
        first = self.ask(6400)['plan']
        self.view['match_seconds'] = 1500
        late = self.ask(6400)['plan']
        self.assertNotEqual(first['name'],late['name'])
        self.assertEqual(late['phase'],'late_game')
        self.assertEqual(self.ask(6400,'What should I buy early game?')['plan']['phase'],'early_game')
        self.view['available'] = False
        self.assertEqual(self.ask(6400)['mode'],'clarification')

    def test_upgrades(self):
        shop = catalogue(self.coach.router.retriever)
        self.assertEqual(quote(shop,'Boundless Spirit',{'Improved Spirit','Extra Spirit'})[0],4800)
        self.assertEqual(quote(shop,'Leech',{'Spirit Lifesteal','Bullet Lifesteal'})[0],3200)
        self.conv.ask('I bought Extra Spirit.')
        self.assertEqual(self.ask(700)['plan']['shortfall'],100)
        buy = self.ask(800)['plan']
        self.assertEqual((buy['name'],buy['action'],buy['cost']),('Improved Spirit','buy',800))
        self.conv.ask('I bought Improved Spirit.')
        self.assertNotIn(self.ask(800)['plan']['name'],['Improved Spirit','Extra Spirit'])

    def test_recheck(self):
        first = self.ask(1200,'Should I buy Healbane?')
        self.conv.commit(first)
        self.assertEqual(first['plan']['shortfall'],400)
        later = self.ask(1600,'Can I afford it now?')
        self.assertEqual(later['plan']['name'],'Healbane')
        self.assertEqual(later['plan']['action'],'buy')
        self.assertNotIn('owned_items',self.conv.facts)

    def test_phase_savings_margin(self):
        text = 'Should I buy Monster Rounds now or save for Improved Spirit?'
        self.assertEqual(self.ask(1400,text)['plan']['action'],'save')
        self.assertEqual(self.ask(1000,text)['plan']['name'],'Monster Rounds')

    def test_observed_counter(self):
        self.view['equipment'] = [dict(hero='Seven',role='enemy',item='Spirit Lifesteal',
                                      score=.95,source='tab',age_seconds=1)]
        text = 'Should I buy Monster Rounds now or save for Healbane against Seven?'
        wait = self.ask(1200,text)
        self.assertEqual(wait['plan']['shortfall'],400)
        self.assertFalse(wait['recommendations'])
        self.assertEqual(self.ask(1600,text)['recommendations'][0]['name'],'Healbane')
        self.view['equipment'][0]['age_seconds'] = 31
        self.assertEqual(self.ask(1200,text)['plan']['name'],'Monster Rounds')

    def test_explicit_counter(self):
        self.assertEqual(self.ask(2800,'What should I buy to counter spirit damage?')['plan']['name'],'Spirit Resilience')
        self.conv.ask('I bought Healbane.')
        self.assertEqual(self.ask(3200,'What should I buy to counter healing?')['mode'],'counter_covered')

    def test_late_recordings(self):
        sessions = json.loads(Path('data/perception/equipment/late-game-builds.json').read_bytes())['sessions']
        for session,hero,enemy in zip(sessions,['Seven','Shiv'],['Haze','Seven'],strict=True):
            board = session['snapshots'][-1]['heroes']
            self.conv.set_fact('player_hero',hero)
            self.view.update(match_seconds=1400,equipment=[
                dict(hero=h,item=n,role=row['role'],source='tab',score=.95,age_seconds=.2)
                for h,row in board.items() for n in row['items'].values()])
            text = f'What should I buy to counter {enemy}?'
            wait = self.ask(2800,text)['plan']
            buy = self.ask(3200,text)['plan']
            self.assertEqual(wait['shortfall'],400)
            self.assertEqual(buy['action'],'buy')
            self.assertEqual(buy['name'],wait['name'])
            self.assertEqual(buy['opponent'],enemy)
            self.assertEqual(buy['threat'],'weapon damage')
            self.assertNotIn(buy['name'],board[hero]['items'].values())


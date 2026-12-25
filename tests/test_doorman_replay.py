"""Regression tests for the Doorman shopping and follow-up paths."""
import unittest
from unittest.mock import Mock
from run_fast_voice_b import Conversation, create_coach
from aura.perception.souls import SoulsReader


class Doorman(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.coach = create_coach()
        cls.coach.client = Mock()

    def setUp(self):
        self.conv = Conversation(self.coach,'The Doorman')
        self.view = dict(available=True,equipment=[])
        self.conv.live = Mock()
        self.conv.live.context.side_effect = lambda snap:(snap,self.view,1)

    def add(self,hero,name,role='self'):
        self.view['equipment'].append(dict(hero=hero,item=name,source='tab',
                                           age_seconds=.5,score=.96,role=role))

    def test_trigger_is_not_damage(self):
        from aura.knowledge.matchup import item_threats
        tags = item_threats(self.coach._item_data('Bullet Resist Shredder'))
        self.assertIn('weapon damage',tags)
        self.assertNotIn('spirit damage',tags)

    def test_board(self):
        self.add('Infernus','Extra Charge','enemy')
        self.add('Bebop','Compress Cooldown','ally')
        self.add('The Doorman','Superior Cooldown')
        result = self.conv.ask('Can you see what the enemy team and my team have bought?')
        self.assertIn('Infernus',result['text'])
        self.assertIn('Bebop',result['text'])
        self.assertEqual(self.conv.ask("Can you see what I've already bought?")['visible_items'],
                         ['Superior Cooldown'])
        self.view['available'] = False
        self.assertNotIn('Bebop',self.conv.ask('Can you see the enemy teams line up?')['text'])

    def test_quotes(self):
        self.add('The Doorman','Superior Cooldown')
        reply = self.conv.ask('Should I buy Spirit Burn, Mystic Reverb or Transcendent Call Down?')
        self.assertIn('Transcendent Cooldown 3200',reply['text'])
        self.assertFalse(reply['recommendations'])
        self.conv.commit(reply)
        reply = self.conv.ask('I have 3400 souls.')
        self.assertEqual(reply['recommendations'][0]['cost'],3200)

    def test_expansion(self):
        self.add('The Doorman','Mystic Expansion')
        reply = self.conv.ask('Should I buy Greater Expansion or save and get Superio Cooldown?')
        self.assertIn('Greater Expansion 2400',reply['text'])
        self.assertIn('Superior Cooldown 3200',reply['text'])
        self.view['equipment'].clear()
        self.add('The Doorman','Greater Expansion')
        reply = self.conv.ask('Should I buy Mystic Expansion or Healbane?')
        self.assertEqual(reply['recommendations'][0]['name'],'Healbane')

    def test_fire_and_flight(self):
        self.conv.set_fact('available_souls',3208)
        result = self.conv.ask('How can I counteract this fire damage from Infernus?')
        self.assertEqual(result['plan']['threat'],'spirit damage')
        self.assertEqual(result['plan']['name'],'Spirit Resilience')
        self.assertEqual(self.conv.ask('Should I buy anything to stop Danny from flying if he is not bothering me too much?')['mode'],'hold')

    def test_phase(self):
        self.conv.set_fact('available_souls',6752)
        result = self.conv.ask('What items should I buy now?')
        self.assertEqual(result['mode'],'clarification')
        self.conv.commit(result)
        self.assertEqual(self.conv.ask('It is late game.')['plan']['phase'],'late_game')

    def test_reading_gap(self):
        reader = SoulsReader()
        reader.read = Mock(side_effect=[900,None,900,300,300,300])
        values = [reader.observe(True,t/10) for t in range(5)]
        self.assertEqual(values,[None,None,900,None,300])
        reader.observe(None,.5)
        self.assertIsNone(reader.observe(True,.6))

    def test_dead(self):
        self.assertEqual(self.conv.ask("I've just died again. What should I do?")['mode'],'respawn')
        self.assertEqual(self.conv.ask('I am dead. Should I buy now?')['mode'],'clarification')

    def test_ability_and_stop(self):
        self.assertIn('Hotel Guest',self.conv.ask('What does my ultimate do?')['text'])
        self.assertEqual(self.conv.ask("Stop, don't say anything.")['mode'],'silent')


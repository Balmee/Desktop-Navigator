"""Regression cases from the December 16 session. No microphone, game or Ollama required."""
import json
import threading
import time
import unittest
from unittest.mock import Mock
from types import SimpleNamespace

from run_fast_voice_b import create_coach, Conversation, TurnManager


class CoachTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.coach = create_coach()

    def setUp(self):
        self.conv = Conversation(self.coach, 'Infernus')
        self.coach.client = Mock()

    def reply(self, advice, **extra):
        self.coach.client.chat.return_value = dict(done_reason='stop', message=dict(
            content=json.dumps(dict(advice=advice, **extra))))

    def test_aliases(self):
        for raw, expected in [
            ('How do I count to Abrams?', 'How do I counter Abrams?'),
            ('How do I count as Vindicta flying?', 'How do I counter Vindicta flying?'),
            ('How do I count of Indicta flying?', 'How do I counter Vindicta flying?'),
            ('Watch that by against Victor.', 'what should I buy against Victor.'),
            ('I have 1600 souls, watched thereby against Abrams.', 'I have 1600 souls, what should I buy against Abrams.'),
            ('How do I count to ten?', 'How do I count to ten?'),
            ('How do I count of Indicta?', 'How do I count of Indicta?')]:
            self.assertEqual(self.conv.prepare(raw), expected)

    def test_objective(self):
        result = self.conv.ask('What is the mid boss?')
        self.assertIn('central objective', result['text'])
        self.assertEqual(result['text'], result['evidence'][0]['text'])
        self.coach.client.chat.assert_not_called()

    def test_budget(self):
        for value in ('no','zero','0'):
            result = self.conv.ask(f'I have {value} souls, what should I buy?')
            self.assertEqual(result['route']['known']['available_souls'], 0)
            self.assertFalse(result['recommendations'])
        self.coach.client.chat.assert_not_called()

    def test_affordability(self):
        self.reply('Reduce enemy healing.', references=['E1'], purchase='E1')
        result = self.conv.ask('I have sixteen hundred souls, what should I buy against Abrams?')
        self.assertTrue(result['success'], result.get('error'))
        self.assertLessEqual(result['recommendations'][0]['cost'],1600)
        self.assertEqual(result['route']['known']['available_souls'],1600)

    def test_offensive_debuff_is_not_resistance(self):
        self.reply('Reduce incoming damage.', references=['E1'], purchase='E1')
        result = self.conv.ask('How do I counter Abrams?')
        names = [e['name'] for e in result['evidence']]
        self.assertIn('Healbane',names)
        self.assertFalse({'Spirit Strike','Mystic Vulnerability','Rusted Barrel'}.intersection(names))

    def test_ownership(self):
        self.reply('Use Siphon Life to heal.', references=[])
        result = self.conv.ask('Explain how I should play against Abrams.')
        self.assertEqual(result['mode'], 'ownership_recovery')
        self.assertNotIn('Use Siphon',result['text'])

    def test_owned_item(self):
        self.reply('Reduce enemy healing.', references=['E1'], purchase='E1')
        result = self.conv.ask('I already have Healbane, what else should I buy against Victor?')
        self.assertTrue(result['success'])
        self.assertNotIn('Healbane',[e['name'] for e in result.get('evidence',[])])

    def test_mechanical_length(self):
        self.reply('Afterburn builds up a burning effect on enemies hit by your weapon and deals spirit damage over time as the burn continues to tick.',references=['E1'])
        result = self.conv.ask('What does Afterburn do?')
        self.assertTrue(result['success'])
        self.assertIn('base_effect',result['evidence'][0]['data'])

    def test_survival_direction(self):
        self.reply('Move away from enemy while shooting to avoid damage.')
        self.assertEqual(self.conv.ask("I'm about to die")['mode'],'tactical')
        self.reply("Don't retreat.")
        self.assertEqual(self.conv.ask("I'm about to die")['mode'],'survival_fallback')

    def test_invalid_survival(self):
        self.reply('Attack immediately.')
        result = self.conv.ask("I'm about to die, what do I do?")
        self.assertEqual(result['mode'],'survival_fallback')


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.entered = threading.Event()
        self.release = threading.Event()
        def ask(draft, text):
            draft.set_fact('player_hero',text)
            if text == 'slow':
                self.entered.set()
                self.release.wait(2)
            if text == 'fail':
                raise TimeoutError('timeout')
            return dict(text=text,transcript=text,success=True)
        class Fake(Conversation):
            pass
        Fake.ask = ask
        self.conv = Fake(None)
        self.conv.live = SimpleNamespace(epoch=1)
        self.rows = []
        self.manager = TurnManager(self.conv,self.rows,lambda:self.now)
        self.addCleanup(self.manager.close)
        self.addCleanup(self.release.set)

    def result(self):
        for _ in range(200):
            ready = self.manager.poll()
            if ready:
                return ready
            time.sleep(.005)
        self.fail('No result')

    def test_slow_then_urgent(self):
        first = self.manager.submit('slow',0)
        self.assertTrue(self.entered.wait(1))
        new = self.manager.submit("I'm about to die",.1)
        self.now = 1.11
        req,row,draft = self.result()
        self.assertEqual(req,new)
        self.assertEqual(row['mode'],'survival_fallback')
        self.assertEqual(self.rows[0]['outcome'],'superseded')
        self.assertNotEqual(first.id,new.id)
        self.manager.finish(req,draft,'played')
        self.release.set()
        self.assertFalse(self.conv.history)
        self.assertFalse(self.conv.facts)

    def test_interruption(self):
        self.manager.submit('old',0)
        old,_,draft = self.result()
        self.manager.submit('new',0)
        self.manager.finish(old,draft,'played')
        req,row,draft = self.result()
        self.assertFalse(self.conv.facts)
        self.manager.finish(req,draft,'played')
        self.assertEqual(self.conv.facts['player_hero'].value,'new')
        self.assertEqual(len(self.conv.history),1)

    def test_focus(self):
        self.manager.submit('old',0)
        req,row,draft = self.result()
        self.conv.live.epoch += 1
        self.manager.finish(req,draft,'played')
        self.assertEqual(row['outcome'],'focus_changed')
        self.assertFalse(self.conv.history)

    def test_playback_failure(self):
        self.manager.submit('old',0)
        req,row,draft = self.result()
        self.manager.finish(req,draft,'playback_error')
        self.assertFalse(self.conv.facts)

    def test_timeout(self):
        self.manager.submit('fail',0)
        req,row,draft = self.result()
        self.assertIn('delivery_notice',row)
        self.manager.finish(req,draft,'played')
        self.assertFalse(self.conv.history)

    def test_deadline(self):
        for text,limit in [('What should I buy?',5),('Should I fight?',2.5)]:
            self.manager.submit(text,0)
            req,row,draft = self.result()
            self.now = limit
            self.assertFalse(self.manager.valid(req))
            self.assertEqual(row['outcome'],'deadline')
            self.now = 0


if __name__ == '__main__':
    unittest.main()

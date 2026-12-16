"""Inventory and team context tests. No live game or LLM required."""
import json
from pathlib import Path
import unittest
from unittest.mock import Mock
from PIL import Image
from run_fast_voice_b import create_coach, Conversation
from aura.perception.equipment import EquipmentReader
from aura.knowledge.shopping import selection


class Shopping(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.coach = create_coach()

    def setUp(self):
        self.conv = Conversation(self.coach,'Infernus')
        self.coach.client = Mock()
        self.coach.client.chat.return_value = dict(done_reason='stop',message=dict(content=json.dumps(
            dict(advice='Reduce enemy healing.',references=['E1'],purchase='E1'))))

    def test_menu(self):
        for text in ('Should I buy Healbane or Knockdown against Abrams?',
                     'Choose between Healbane and Knockdown',
                     'Healbane or Knockdown?', 'I have Healbane or Knockdown, which should I pick?', 'What should I buy against Abrams, Healbane or Knockdown?'):
            self.assertEqual([e.name for e in selection(text,self.coach.router.resolver)],['Healbane','Knockdown'])
        result=self.conv.ask('Should I buy Healbane or Knockdown against Abrams?')
        self.assertEqual(result['recommendations'][0]['name'],'Healbane')
        self.assertEqual([e['name'] for e in result['evidence']],['Healbane','Knockdown'])
        self.assertNotIn('owned_items',self.conv.facts)

    def test_limits(self):
        result=self.conv.ask('I have 1600 souls. Should I buy Healbane or Knockdown?')
        self.assertEqual(result['recommendations'][0]['name'],'Healbane')
        self.conv.ask('I already bought Healbane.')
        self.assertFalse(self.conv.ask('Healbane or Knockdown?')['recommendations'])
        self.assertEqual(self.conv.ask('Healbane or Imaginary Boots?')['mode'],'clarification')
        self.coach.client.chat.assert_not_called()

    def test_teams(self):
        view=dict(available=True,equipment=[dict(role=role,hero=hero,item=name,score=.95,
                  source='tab',age_seconds=age) for role,hero,name,age in [
            ('self','Infernus','Healbane',1),('enemy','Abrams','Knockdown',1),
            ('ally','Victor','Toxic Bullets',1),('enemy','Haze','Inhibitor',31)]])
        self.conv.live=Mock()
        self.conv.live.context.side_effect=lambda snap:(snap,view,1)
        result=self.conv.ask('Choose between Healbane and Knockdown')
        self.assertEqual(result['recommendations'][0]['name'],'Knockdown')
        known=result['route']['known']
        self.assertEqual(known['owned_items'],('Healbane',))
        self.assertIn('Toxic Bullets',known['equipment_effects'])
        self.assertNotIn('Haze',known['visible_equipment']['enemy'])
        self.assertEqual(self.conv.ask('What items do I own?')['visible_items'],['Healbane'])


class Reader(unittest.TestCase):
    def test_shared_icon_is_unknown(self):
        reader=EquipmentReader('Infernus')
        root=Path('data/knowledge/assets')
        image=Image.open(next((root/'items'/'1254091416').glob('*.webp'))).convert('RGBA')
        tile=Image.new('RGB',image.size)
        tile.paste(image,mask=image.getchannel('A'))
        self.assertIsNone(reader.library.match(tile,'item'))

    def test_synthetic_board(self):
        root=Path('data/knowledge/assets')
        assets=json.loads((root/'manifest.json').read_bytes())['assets'].values()
        reader=EquipmentReader('Infernus')
        image=Image.new('RGB',(1920,1080))
        for n,(hero,item) in enumerate([('Infernus','Healbane'),('Victor','Toxic Bullets'),('Abrams','Reactive Barrier')]):
            boxes=[]
            for i,(name,kind) in enumerate([(hero,'portrait'),(item,'icon')]):
                path=next(a['local_path'] for a in assets if a['entity_name']==name and a['asset_type']==kind)
                with Image.open(root/path) as src:
                    icon=src.convert('RGBA')
                    pos=(i*300,n*300)
                    image.paste(icon,pos,icon.getchannel('A'))
                    boxes.append([*pos,pos[0]+icon.width,pos[1]+icon.height])
            reader.layout['board'].append(dict(side=n//2,portrait=boxes[0],slots=[boxes[1]]))
        reader.observe(image,True,1,1)
        self.assertFalse(reader.snapshot(1))
        reader.observe(image,True,1.2,2)
        self.assertEqual({x['role']:x['item'] for x in reader.snapshot(2)},
                         dict(self='Healbane',ally='Toxic Bullets',enemy='Reactive Barrier'))
        self.assertEqual(reader.snapshot(32),[])
        reader.observe(None,False,3,3)
        self.assertEqual(reader.snapshot(3),[])


if __name__=='__main__':
    unittest.main()

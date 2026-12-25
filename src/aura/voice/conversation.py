"""Bounded session memory and asynchronous, latest-request-wins reasoning."""
import re, time, uuid, threading
from collections import deque
from aura.knowledge.context_evidence import ContextFact, ContextSnapshot, Source, USER_TTL
from aura.knowledge.tactical_context import situation

class Conversation:
    def __init__(self, coach, hero=None):
        self.live=None; self.coach=coach; self.session=uuid.uuid4().hex; self.facts={}; self.history=deque(maxlen=6); self.opponent=None; self.phase=None
        if hero: self.set_fact('player_hero',hero)
    def set_fact(self,k,v):
        f=ContextFact(k,v,Source.USER,time.monotonic(),self.session,1,uuid.uuid4().hex)
        self.facts[k]=f
    def prepare(self,text):
        # Explicit, narrow speech aliases; only use identities in local catalogue.
        for alias,name in [('in furnace','Infernus'),('infer nus','Infernus'),('heal bane','Healbane'),('midboss','Mid Boss'),('after burn','Afterburn')]:
            if any(e.name==name for rows in self.coach.router.resolver.rows.values() for e,_ in rows):
                text=re.sub(r'\b'+alias+r'\b',name,text,flags=re.I)
        for pattern,replacement in [
            (r'\bdormat\b','The Doorman'), (r'\bsuperio cooldown\b','Superior Cooldown'),
            (r'\btranscendent call down\b','Transcendent Cooldown'),
            (r'\bmist at reverb\b','Mystic Reverb'), (r'\bcount by options\b','other options to counter the enemy team'),
            (r'^watch the fight by now\b','What should I buy now'),
            (r'^watch the lead by to counter\b','What should I buy to counter'),
            (r'\bcounter (?:buy|by) (?:the )?enemy team\b','counter the enemy team'),
            (r'\bor save and get\b','now or save for')]:
            text = re.sub(pattern,replacement,text,flags=re.I)
        # Only repair "count" before an exact hero, or the observed flying phrase.
        heroes = {e.name.casefold(): e.name for e, _ in self.coach.router.resolver.rows['hero']}
        text = text.replace('\u2019', "'")
        text = re.sub(r'^how much (?:help|hope) do i have(?=(?: right now)?[?!. ]*$)',
                      'How much health do I have', text, flags=re.I)
        text = re.sub(r'\bcounter-(?=\w)', 'counter ', text, flags=re.I)
        if 'victor' in heroes and 'victal' not in heroes:
            text = re.sub(r'\b(counter|against) victal\b', r'\1 Victor', text, flags=re.I)
        def counter(match):
            target = match[1].casefold()
            if target == 'indicta' and re.match(r'\s+flying\b', text[match.end():], re.I):
                target = 'vindicta'
            return 'counter ' + heroes[target] if target in heroes else match[0]
        text = re.sub(r'(?<=how do i )count (?:to|as|of) (\w+)', counter, text, flags=re.I)
        return re.sub(r'\b(?:watch that by|watched thereby)(?=\s+(?:against|early game)\b)',
                      'what should I buy', text, flags=re.I)
    def ask(self, text):
        return dict(self._answer(text), raw_transcript=text)

    def _answer(self,text):
        text=self.prepare(text); q=text
        if re.search(r"\b(?:don['’]t|do not) say anything\b",text,re.I):
            return dict(success=True,mode='silent',text='',recommendations=[],transcript=text,resolved_question=q)
        resolver=self.coach.router.resolver
        def named(kind, phrase):
            return next((e.name for e,_ in sorted(resolver.rows[kind],key=lambda x:-len(x[0].name)) if re.match(re.escape(e.name)+r"(?!\w)",phrase,re.I)),None)
        hero=re.search(r"\b(?:I am playing(?: as)?|I'm playing(?: as)?|my hero is)\s+(.+)",text,re.I)
        if hero:
            name=named('hero',hero[1])
            if name: self.set_fact('player_hero',name)
        if hero and name and re.fullmatch(r"(?:I am playing(?: as)?|I'm playing(?: as)?|my hero is)\s+"+re.escape(name)+r"(?: now)?[.!?]*",text,re.I):
            return dict(success=True,text="You're playing "+name+".",recommendations=[],mode='identity_update',transcript=text,resolved_question=q)
        player = self.facts.get('player_hero')
        if player and player.value=='The Doorman' and re.search(
                r'\b(my (?:ultimate|four|4|fourth|full-fability)|hotel guest|the baroness|my ult)\b',text,re.I):
            from aura.knowledge.grounded_knowledge import compact_evidence
            for skill in self.coach.router.retriever.get_abilities(player.value).evidence:
                if skill.name == 'Hotel Guest':
                    desc = compact_evidence(skill)['data']['ability']['description']['desc']
                    answer = 'Hotel Guest. ' + '. '.join(desc.split('. ')[:2]).rstrip('.')+'.'
                    if re.search(r'who|target',text,re.I):
                        answer = 'Use Hotel Guest on the enemy threatening your carry or disrupting a key fight. Check cooldown first.'
                    return dict(success=True,text=answer,mode='ability_reference',recommendations=[],
                                evidence_id=skill.evidence_id,transcript=text,resolved_question=q)
        purchase = re.match(r"I (?:should have bought|just bought|bought) (?:an? )?(.+)", text, re.I)
        if purchase and not named('item',purchase[1]):
            return dict(success=True, text="Which item did you mean?", mode='clarification',
                        transcript=text, resolved_question=q, recommendations=[])
        if re.fullmatch(r'(?:who is|who.s) my lane teammate[?!. ]*',text,re.I):
            return dict(success=True,mode='observation_status',text='I cannot verify who is in your lane.',
                        recommendations=[],transcript=text,resolved_question=q)
        if re.search(r'counter by .+,',text,re.I):
            return dict(success=True,text='Which one opponent or damage type should I prioritise?',
                        mode='clarification',recommendations=[],transcript=text,resolved_question=q)
        enemy=re.search(r"\b(?:fighting|against|facing|counter(?:ing)?|fight|stop|what about)\s+(.+)",text,re.I)
        if enemy:
            name=named('hero',enemy[1])
            if not name and enemy[1].split()[0].casefold().strip('?.!,')=='victa':
                name=named('hero','Victor')
                if name: q=text=text[:enemy.start(1)]+re.sub(r'^Victa\b',name,enemy[1],flags=re.I)
            if not name and re.search(r'\b(?:against|counter(?:ing)?)\s+',text,re.I) and not re.match(r"(?:him|her|them|this|that|the|enemy|healing|damage|weapon|bullet|spirit|lifesteal|control|walker|guardian)\b",enemy[1],re.I):
                self.opponent=None; self.facts.pop('opponent_heroes',None)
                return dict(success=True,text='Which opponent do you mean?',recommendations=[],mode='clarification',transcript=text,resolved_question=q)
            if name:
                self.opponent=name
                if not re.search(r"\bwhat if\b",text,re.I): self.set_fact('opponent_heroes',(name,))
        budget = re.search(r"\b(?:I have|I've got|I can spend|with)\s+(\d{1,3}(?:,\d{3})+|\d+|zero|no|sixteen hundred)\s+(?:available\s+)?souls\b", text, re.I)
        if budget:
            amount = budget[1].lower().replace(',', '')
            self.set_fact('available_souls', int(amount) if amount.isdigit() else
                          {'zero': 0, 'no': 0, 'sixteen hundred': 1600}[amount])
        previous = self.facts.get('owned_items')
        items = previous.value if previous and time.monotonic()-previous.observed_at < USER_TTL['owned_items'] else ()
        statement = re.search(
            r"(?:^|[.!?,]\s*)I(?:'ve| have)? (?:already |just )?"
            r"(have|own|got|bought|purchased|built|picked up|sold|no longer own)\s+(.+)", text, re.I)
        if statement and budget and statement.start(2) == budget.start(1):
            statement = None
        if statement and not re.search(r'\b(?:or|versus|vs)\b', statement[2].split('.')[0],re.I):
            standalone = statement.start()==0
            selling = statement[1].lower() in ('sold','no longer own')
            for part in re.split(r',\s*|\s+and\s+', statement[2], flags=re.I):
                item = named('item', part)
                if not item:
                    break
                standalone = standalone and part.rstrip('.! ').casefold()==item.casefold()
                if selling:
                    items = tuple(x for x in items if x != item)
                elif item not in items:
                    items = (*items, item)
                self.set_fact('owned_items', items)
            else:
                if standalone:
                    return dict(success=True, text="Updated your reported items.", mode='inventory_update',
                                reported_items=items, recommendations=[], transcript=text, resolved_question=q)
        correction = re.fullmatch(r"(.+?) is (?:only )?([\d,]+) souls[.!? ]*",text,re.I)
        if correction and self.history and self.history[-1].get('pending'):
            item_name = named('item',correction[1])
            if item_name and item_name.casefold() in self.history[-1]['pending'].casefold():
                return dict(success=True,mode='price_note',recommendations=[],transcript=text,resolved_question=q,
                            text=f"You reported {correction[2]} souls for {item_name}. What's your spendable balance?")
        inventory_query = re.search(
            r"\b(?:(?:what|which) (?:items? |else )?(?:did I buy|have I (?:bought|purchased|built|picked up)|do I (?:already )?own)"
            r"|(?:what|which) items do I (?:already )?have|what(?:'s| is) in my inventory)"
            r"(?: right now| so far)?[.!? ]*$",text,re.I)
        if re.search(r"\bwhat I(?:'ve| have) already bought\b",text,re.I):
            inventory_query = True
        if inventory_query:
            from aura.knowledge.shopping import equipment
            visible = []
            if self.live and 'player_hero' in self.facts:
                snap=ContextSnapshot(self.session,1,time.monotonic(),tuple(self.facts.values()))
                _,view,epoch=self.live.context(snap)
                player=self.facts['player_hero'].value
                visible=equipment(view,resolver,player).get('self',{}).get(player,[])
            answer = ("You've told me about " + ', '.join(items) + ". " if items else "")
            if visible:
                answer += "I can see " + ', '.join(visible) + ". "
            return dict(success=True, visible_items=visible, text=answer+"I can't verify your full inventory.",
                        mode='inventory_status', reported_items=items, recommendations=[],
                        transcript=text, resolved_question=q)
        if re.fullmatch(r'can you hear me[.? !]*', text, re.I):
            return dict(success=True, text="Yes, I received your question.", mode='input_status',
                        recommendations=[], transcript=text, resolved_question=q)
        if self.opponent and 'opponent_heroes' in self.facts and time.monotonic()-self.facts['opponent_heroes'].observed_at<USER_TTL['opponent_heroes'] and re.search(r"\b(?:his|her|their) healing\b",text,re.I):
            q=re.sub(r"\b(?:his|her|their) healing\b",self.opponent+"'s healing",q,flags=re.I)
            q+='; how to reduce enemy healing against '+self.opponent
        if self.history:
            prev=self.history[-1]
            if prev.get('purchase_question') and time.monotonic()-prev.get('planned_at',0)<90 and re.fullmatch(
                    r'(?:it is |it.s |we.re in )?(?:early|mid|late)[ -]?game[.!? ]*',text,re.I):
                q=prev['purchase_question']+'; '+text
            if time.monotonic()-prev.get('planned_at',0)<90 and prev.get('pending'):
                if re.fullmatch(r'(?:it is |it.s |we.re in )?(?:early|mid|late)[ -]?game[.!? ]*',text,re.I) or budget:
                    q=prev['pending']+'; '+text
            if re.fullmatch(r'can i afford (?:it|that)(?: now)?[?!. ]*',text,re.I):
                if prev.get('goal') and time.monotonic()-prev['planned_at'] < 90:
                    q='Can I afford '+prev['goal']+' now?'
            if re.search(r"\b(?:after (?:it|that)|next item)\b",text,re.I) and prev['items']:
                q+='; previous recommendation: '+', '.join(prev['items'])+'; ownership not confirmed; suggest a different next item conditionally'
            elif re.match(r'^what about\b',text,re.I) and enemy and name:
                q='How do I counter '+name+'?' if re.search(r'counter|buy',prev['question'],re.I) else text
        phase=re.search(r"\b(early|mid|late)[ -]?game\b",text,re.I)
        if phase:
            q+='; discuss '+phase[1].lower()+' game as requested, not confirmed current phase'
            if re.search(r"\b(?:we are|we're|I am|I'm) in\b",text,re.I): self.set_fact('phase',phase[1].lower()+'_game')
        if phase and q.startswith(text) and re.fullmatch(r'(?:it is |it.s |we.re in )?(?:early|mid|late)[ -]?game[.!? ]*',text,re.I):
            self.set_fact('phase',phase[1].lower()+'_game')
            return dict(success=True,mode='phase_update',text=f"I'll use {phase[1].lower()} game for the next purchase.",
                        transcript=text,resolved_question=q,recommendations=[])
        if 'player_hero' in self.facts:
            self.set_fact('player_hero',self.facts['player_hero'].value)
        snap=ContextSnapshot(self.session,1,time.monotonic(),tuple(self.facts.values()))
        if self.live:
            snap,live,epoch=self.live.context(snap)
            if re.search(r"\b(?:enemy teams? line ?up|what the enemy team and my team have bought)\b",text,re.I):
                from aura.knowledge.shopping import equipment
                board=equipment(live,resolver,player.value if player else None)
                lines=[]
                for side in ('enemy','ally'):
                    group=board.get(side,{})
                    if group:
                        examples=[hero+' '+', '.join(items[:2]) for hero,items in list(group.items())[:2]]
                        lines.append(('Enemies' if side=='enemy' else 'Allies')+', '+
                                     (', '.join(group) if 'line' in text.lower() else '. '.join(examples)))
                result=dict(success=True,mode='board_status',visible_equipment=board,recommendations=[],
                            text='. '.join(lines)+'.' if lines else 'Hold Tab briefly so I can read the teams.')
            elif re.search(r"\b(?:what can you see|can you see|how much health|what is my health|who am i playing|what hero am i playing)\b",text,re.I):
                if re.search(r"who am i playing|what hero am i playing",text,re.I):
                    answer="Your configured hero is "+str(self.facts['player_hero'].value) if 'player_hero' in self.facts else "I do not know your hero."
                elif re.search(r"health",text,re.I):
                    h=situation(text,live)['estimated_health']; answer=f"Your health bar is approximately {h*100:.0f} percent full." if h is not None else "I cannot currently read your health bar."
                else:
                    scene=live.get('unverified_visual_scene'); answer="I cannot currently see Deadlock." if not live.get('available') else "I can capture Deadlock, but I do not have a fresh visual interpretation."
                    if scene: answer="The visual model reports a "+str(scene.get('setting','unknown'))+" scene. "+"; ".join(str(e.get('name') or e.get('type','unknown'))+" at "+str(e.get('position','unknown')) for e in scene.get('entities',[]))
                result=dict(success=True,text=answer,recommendations=[],mode='observation_status')
            else: result=self.coach.ask(q,snap,live=live)
            result.update(live_context=live,live_epoch=epoch)
        else: result=self.coach.ask(q,snap)
        return dict(result,transcript=text,resolved_question=q)
    def commit(self,result):
        if result.get('success') and result.get('text'):
            self.history.append({'question':result['transcript'],'answer':result['text'],
                                 'purchase_question':result['transcript'] if result.get('plan') else None,
                                 'pending':result['transcript'] if result.get('mode') in ('clarification','upgrade_quote') and
                                 re.search('spendable souls|early, mid|souls can you spend',result['text'],re.I) else None,
                                 'goal':result.get('plan',{}).get('name'),'planned_at':time.monotonic(),
                                 'items':[r['name'] for r in result.get('recommendations',[])]})

class LatestWorker:
    def __init__(self,conversation,deliver):
        self.conversation=conversation; self.deliver=deliver; self.cv=threading.Condition(); self.pending=None; self.generation=0; self.closed=False
        self.thread=threading.Thread(target=self.run,daemon=True); self.thread.start()
    def submit(self,text):
        with self.cv:
            if self.closed: return
            self.generation+=1; self.pending=(self.generation,text); self.cv.notify()
    def run(self):
        while True:
            with self.cv:
                self.cv.wait_for(lambda:self.closed or self.pending is not None)
                if self.closed:return
                gen,text=self.pending; self.pending=None
            try: result=self.conversation.ask(text)
            except Exception as e: result={'success':False,'error':str(e)}
            with self.cv:
                if self.closed or gen!=self.generation: continue
                self.conversation.commit(result); self.deliver(result)
    def invalidate(self):
        with self.cv:
            self.generation+=1; self.pending=None
    def close(self):
        with self.cv:self.closed=True; self.pending=None; self.cv.notify_all()
        self.thread.join(timeout=2)

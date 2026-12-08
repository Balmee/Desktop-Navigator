import re
from difflib import SequenceMatcher

def reject_reason(u,t,recent=''):
    if not t.success:return 'transcription_failed'
    words=re.findall(r'\w+',t.text.casefold())
    if not words:return 'empty'
    if u.speech_seconds<.256 or u.rms_amplitude<.0005:return 'weak_audio'
    if t.segments and all(s.no_speech_probability>.6 and s.average_log_probability<-.8 for s in t.segments):return 'low_confidence_non_speech'
    for n in range(1, min(7,len(words)//3+1)):
        for i in range(len(words)-3*n+1):
            if words[i:i+n]==words[i+n:i+2*n]==words[i+2*n:i+3*n]:return 'repeated_phrase'
    if len(words)>=5 and recent and SequenceMatcher(None,' '.join(words),' '.join(re.findall(r'\w+',recent.casefold()))).ratio()>.8:return 'possible_playback_echo'
    return None

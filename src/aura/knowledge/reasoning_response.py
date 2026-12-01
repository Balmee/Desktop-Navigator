"""Structured model output; factual validation is a separate step."""
def response_schema():
    text={'type':'string','minLength':1,'maxLength':1200}
    refs={'type':'array','items':{'type':'string'},'minItems':1,'maxItems':8,'uniqueItems':True}
    def obj(fields):
        return {'type':'object','properties':fields,'required':list(fields),'additionalProperties':False}
    return obj({'recommendations':{'type':'array','maxItems':3,'items':obj({'evidence_id':{'type':'string'},'reason':text,'supporting_evidence_ids':refs})},'advice':{'type':'array','maxItems':5,'items':obj({'text':text,'evidence_ids':{'type':'array','items':{'type':'string'},'maxItems':8,'uniqueItems':True}})},'uncertainties':{'type':'array','maxItems':5,'items':text}})

def validate_shape(value,schema=None):
    schema=response_schema() if schema is None else schema
    kind=schema['type']
    if kind=='object':
        if type(value) is not dict or set(value)!=set(schema['required']): raise ValueError('Invalid response fields')
        for k,v in value.items(): validate_shape(v,schema['properties'][k])
    elif kind=='array':
        if type(value) is not list or not schema.get('minItems',0)<=len(value)<=schema['maxItems']: raise ValueError('Invalid array')
        for v in value: validate_shape(v,schema['items'])
        if schema.get('uniqueItems') and len(set(value))!=len(value): raise ValueError('Duplicate references')
    elif kind=='string':
        if type(value) is not str or not value.strip() or len(value)>schema.get('maxLength',200): raise ValueError('Invalid text')
    return value

"""Offline MiniLM sentence retrieval, prototype classification and optional local drafts."""
import re
from functools import lru_cache
from importlib.util import find_spec
from pathlib import Path
from threading import Lock

from .nlp import extract


MODEL_DIR = Path('runtime/models')
_lock = Lock()


def installed(name):
    package = 'sentence_transformers' if name == 'minilm' else 'transformers'
    return find_spec(package) is not None and all(
        (MODEL_DIR / name / file).is_file()
        for file in ('model.safetensors', 'tokenizer.json', 'config.json')
    )


class ModelUnavailable(RuntimeError):
    pass


@lru_cache(maxsize=1)
def _encoder():
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(str(MODEL_DIR / 'minilm'), device='cpu', local_files_only=True,
                               trust_remote_code=False, model_kwargs={'use_safetensors': True})


@lru_cache(maxsize=1)
def _generator():
    from transformers import AutoModelForCausalLM, AutoTokenizer
    path = MODEL_DIR / 'qwen'
    return (AutoTokenizer.from_pretrained(path, local_files_only=True),
            AutoModelForCausalLM.from_pretrained(path, local_files_only=True, use_safetensors=True))


# Only source snippets and class prototypes are cached, never the user's question.
_vectors = {}


def similarities(question, passages):
    if not installed('minilm'):
        raise ModelUnavailable('MiniLM is not installed. Prepare local models or select keyword search.')
    with _lock:
        try:
            missing = list(dict.fromkeys(p for p in passages if p not in _vectors))
            vectors = _encoder().encode([question, *missing], normalize_embeddings=True,
                                        show_progress_bar=False, batch_size=32)
            _vectors.update(zip(missing, vectors[1:]))
            scores = [float(vectors[0] @ _vectors[p]) for p in passages]
            while len(_vectors) > 2048:
                _vectors.pop(next(iter(_vectors)))
            return scores
        except Exception as exc:
            raise ModelUnavailable('Local MiniLM inference failed. Check the neural environment and weights.') from exc


# Hand-authored reference descriptions, not training examples or test-set labels.
PROTOTYPES = {
    'flood': ('El agua del río salió de su cauce y cubrió los barrios.', 'Rising water flooded the streets.'),
    'fire': ('El fuego arrasó un edificio.', 'A blaze burned through the forest.'),
    'earthquake': ('Un fuerte temblor de tierra se sintió en la ciudad.', 'The ground shook during an earthquake.'),
    'storm': ('La población sufrió fuertes vientos, truenos y lluvia.', 'A severe storm hit the town.'),
    'landslide': ('Un derrumbe de rocas y barro cayó desde el cerro.', 'A landslide buried the road.'),
    'drought': ('La falta prolongada de lluvia dejó los campos sin agua.', 'Crops failed after months of drought.'),
    'other': ('Se inauguró una obra municipal.', 'A routine public service announcement.', 'El equipo ganó el partido.'),
}
REFERENCES = [(kind, sentence) for kind, examples in PROTOTYPES.items() for sentence in examples]
NON_EVENT = re.compile(
    r'\b(?:simulacro|simulaci[oó]n|drill|exercise|en caso de|in case of|hypothetical|'
    r'no (?:hubo|ocurri[oó]|se registr[oó]|se report[oó]|hay|se produjo)|descart\w+|'
    r'posible|pron[oó]stic\w*|forecast\w*|ruled out|no (?:\w+ ){0,2}(?:flood|fire|earthquake|storm|landslide|drought)|'
    r'false alarm|falsa alarma|goles|goals)\b', re.I)


def contextual_extract(text):
    if not installed('minilm'):
        raise ModelUnavailable('MiniLM is not installed.')
    decisions = []

    def classify(sentence, explicit):
        if len(decisions) >= 128:
            raise ValueError('Contextual analysis supports up to 128 sentences per document')
        if NON_EVENT.search(sentence):
            decisions.append({'method': 'context_exclusion'})
            return None
        scores = similarities(sentence, [ref for _, ref in REFERENCES])
        best = max(range(len(scores)), key=scores.__getitem__)
        kind, score = REFERENCES[best][0], scores[best]
        inferred = kind if kind != 'other' and score >= 0.44 else None
        decisions.append({'method': 'lexical' if explicit else 'prototype', 'nearest': kind,
                          'cosine': round(score, 4), 'accepted': explicit or inferred is not None})
        return 'explicit' if explicit else inferred

    events = extract(text, classify)
    return events, {'kind': 'hybrid_minilm', 'threshold': 0.44, 'sentences': decisions}


def draft(question, source, language):
    """Draft from the highest-ranked passage. Cross-language requests use literal translation."""
    if not installed('qwen'):
        raise ModelUnavailable('Local Qwen weights are missing.')
    quote = source['quote']
    if len(quote) > 400:
        return None
    target = 'Spanish' if language == 'es' else 'English'
    if source['language'].casefold().split('-')[0] == language:
        instruction = (f'Answer in {target} using only the given report. Restate the complete report in one '
                       'short factual sentence preserving the event type, names and numbers. Do not infer causes or other facts.')
        prompt = f'Question: {question}\nReport: {quote}'
    else:
        instruction = (f'Translate the news report into {target}. Only output the literal translation. '
                       f'Keep names and numbers unchanged. If already in {target}, copy the text.')
        prompt = quote
    messages = [{'role': 'system', 'content': instruction}, {'role': 'user', 'content': prompt}]
    with _lock:
        try:
            tokenizer, model = _generator()
            tokens = tokenizer.apply_chat_template(messages, add_generation_prompt=True,
                                                   return_tensors='pt', return_dict=True)
            output = model.generate(**tokens, max_new_tokens=80, do_sample=False,
                                    temperature=None, top_p=None, top_k=None)
            reply = tokenizer.decode(output[0, tokens['input_ids'].shape[1]:], skip_special_tokens=True).strip()
        except Exception as exc:
            raise ModelUnavailable('Local Qwen inference failed. Check the neural environment and weights.') from exc
    numbers = r'\d+(?:[.,]\d+)*'
    if sorted(re.findall(numbers, reply)) != sorted(re.findall(numbers, quote)):
        return None
    if any(place.casefold() not in reply.casefold() for place in source['locations']):
        return None
    if NON_EVENT.search(reply) or not re.search(TRANSLATIONS[source['event_type']][language], reply, re.I):
        return None
    return reply or None


TRANSLATIONS = {
    'earthquake': {'es': r'\b(?:terremoto|temblor|sismo)\b', 'en': r'\b(?:earthquake|quake)\b'},
    'flood': {'es': r'\binundación\b', 'en': r'\bflood(?:ing)?\b'},
    'storm': {'es': r'\btormenta\b', 'en': r'\bstorm\b'},
    'landslide': {'es': r'\b(?:deslizamiento|derrumbe|huaico)\b', 'en': r'\blandslide\b'},
    'fire': {'es': r'\bincendio\b', 'en': r'\b(?:wild)?fire\b'},
    'drought': {'es': r'\bsequía\b', 'en': r'\bdrought\b'},
}

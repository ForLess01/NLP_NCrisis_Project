"""Build the offline speaker view, reports/NCrisis-Prompter.html.

The spoken text comes from the \\nota entries of presentacion.tex, so the deck stays its
single source. guion.json adds timing, emphasis and the demo steps. Needs pdftoppm (Poppler).
"""
import base64
import json
import re
import subprocess
import tempfile
from pathlib import Path

REPORTS = Path(__file__).resolve().parent.parent / 'reports'
FOLDER = REPORTS / 'presentacion' / 'prompter'
PDF = REPORTS / 'NCrisis-Presentacion.pdf'
OUTPUT = REPORTS / 'NCrisis-Prompter.html'
WORDS_PER_PARAGRAPH = 26


def encode(path):
    return base64.b64encode(path.read_bytes()).decode('ascii')


def slide_image(png):
    """Use PNG for diagrams and JPEG for slides with photos, whichever is smaller."""
    jpeg = png.with_suffix('.jpg')
    if jpeg.stat().st_size < png.stat().st_size:
        return 'image/jpeg;base64,' + encode(jpeg)
    return 'image/png;base64,' + encode(png)


def read_slides(source):
    """Return (title, stage direction, spoken text) per frame, in page order."""
    slides = []
    for frame in re.split(r'\\begin\{frame\}', source)[1:]:
        title = re.match(r'\{([^}]*)\}', frame)
        note = re.search(r'\\nota\{\d+\}\{([^{}]*)\}\{([^{}]*)\}', frame)
        if not note:
            raise ValueError(f'Slide {len(slides) + 1} has no speaker note')
        slides.append((title and title[1], note[1], note[2]))
    return slides


def paragraphs(text):
    """Group sentences into short blocks that are easy to read aloud."""
    blocks = []
    for sentence in re.split(r'(?<=[.?!])\s+', text):
        if blocks and len((blocks[-1] + ' ' + sentence).split()) <= WORDS_PER_PARAGRAPH:
            blocks[-1] += ' ' + sentence
        else:
            blocks.append(sentence)
    return blocks


def emphasize(text, phrases):
    for phrase in phrases:
        if text.count(phrase) != 1:
            raise ValueError(f'Emphasis must match exactly once: {phrase}')
        text = text.replace(phrase, f'*{phrase}*')
    return text


def build_cues(slides, script):
    cues = []
    for page, (title, direction, speech) in enumerate(slides, 1):
        entry = script['slides'].get(str(page), {})
        title = entry.get('title', title)
        if page == script['demo']['page']:
            for step in script['demo']['steps']:
                cues.append([page, step['seconds'], step.get('cue', title), step['direction'], *step['speech']])
            continue
        speech = emphasize(speech, entry.get('emphasis', []))
        cues.append([page, entry.get('seconds', 0), title, direction, *paragraphs(speech)])
    return cues


def main():
    script = json.loads((FOLDER / 'guion.json').read_text(encoding='utf-8'))
    slides = read_slides((REPORTS / 'presentacion' / 'presentacion.tex').read_text(encoding='utf-8'))
    with tempfile.TemporaryDirectory() as temporary:
        target = Path(temporary) / 'p'
        subprocess.run(['pdftoppm', '-r', '290', '-png', PDF, target], check=True)
        subprocess.run(['pdftoppm', '-r', '290', '-jpeg', '-jpegopt', 'quality=88', PDF, target], check=True)
        thumbs = [slide_image(path) for path in sorted(Path(temporary).glob('p-*.png'))]
    if len(thumbs) != len(slides):
        raise ValueError(f'The PDF has {len(thumbs)} pages and the source {len(slides)} frames; rebuild the slides')
    demo = script['demo']
    recorded = [step for step in demo['steps'] if 'clip' in step]
    values = {
        'CUES': build_cues(slides, script),
        'THUMBS': thumbs,
        'CLIPS': {step['clip']: encode(FOLDER / f"{step['clip']}.mp4") for step in recorded},
        'DEMO': [[step['cue'], step['clip'], step['captions']] if 'clip' in step else None for step in demo['steps']],
        'PARTS': script['parts'],
        'SECTIONS': script['sections'],
    }
    page = (FOLDER / 'plantilla.html').read_text(encoding='utf-8')
    for name, value in values.items():
        text = json.dumps(value, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')
        page = page.replace('{{' + name + '}}', text)
    page = page.replace('{{DEMO_PAGE}}', str(demo['page']))
    logo = REPORTS.parent / 'src' / 'ncrisis' / 'static' / 'ncrisis.svg'
    page = page.replace('{{LOGO}}', encode(logo))
    if '{{' in page:
        raise ValueError('The template has an unfilled placeholder')
    OUTPUT.write_text(page, encoding='utf-8')
    total = sum(cue[1] for cue in values['CUES'])
    print(f'Built reports/{OUTPUT.name}: {len(slides)} slides, {len(values["CUES"])} cues, {total // 60}:{total % 60:02d}')


if __name__ == '__main__':
    main()

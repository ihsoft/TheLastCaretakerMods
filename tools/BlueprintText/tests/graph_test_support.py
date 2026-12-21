"""Inspect the same SVG the offline viewer builds. Node is only needed by tests."""
import atexit
import functools
import json
import re
import subprocess
from pathlib import Path

from tools.BlueprintText.render_graph import VIEW_OPTIONS, graph_model, review_document


@functools.cache
def _worker():
    # Reuse one Node process across the Python suite, especially on Windows.
    proc = subprocess.Popen(['node', str(Path(__file__).with_name('test_graph_model.js'))],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE)

    @atexit.register
    def close():
        proc.stdin.close()
        proc.wait()
        proc.stdout.close()

    return proc


def _variants(**payload):
    proc = _worker()
    proc.stdin.write(json.dumps(payload).encode() + b'\n')
    proc.stdin.flush()
    line = proc.stdout.readline()
    if not line:
        raise RuntimeError(f'Graph test renderer exited with code {proc.wait()}')
    return json.loads(line)


def page_views(page):
    payload = re.search(r'<script type="application/json" id="graph-data">(.*?)</script>', page, re.S)[1]
    return {key: value['svg'] for key, value in _variants(**json.loads(payload), columns=8).items()}


def rendered(document, selection=None, view='simplified', direction='TB', review=None, before=None,
           group_chains=None, expressions=None, include_editor=False, columns=8, **context):
    if review is not None:
        document = review_document(document, before, review, selection)
    group, expr = VIEW_OPTIONS[view]
    options = (group if group_chains is None else group_chains, expr if expressions is None else expressions)
    view = next(k for k, v in VIEW_OPTIONS.items() if v == options)
    cards = {}
    model = graph_model(document, selection, view, cards, **context)
    result = _variants(models={view: model}, cards=list(cards), columns=columns,
                       directions=[direction], showEditor=include_editor)[view+'-'+direction]
    return result, model


def render(*args, **kwargs):
    result, model = rendered(*args, **kwargs)
    return result['svg'], model['title'], len(result['data']['nodes']), len(result['data']['edges'])


def position(card):
    return tuple(map(float, card.get('transform')[10:-1].split(',')))

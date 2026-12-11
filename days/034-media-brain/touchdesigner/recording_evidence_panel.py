"""Show actual public fMRI benchmark results in the Day 34 recording dashboard."""

import json
from math import isfinite
from pathlib import Path
from time import monotonic

import cv2


EVIDENCE_RECT = (927, 449, 321, 230)
_EVIDENCE_INK = (20, 27, 38)
_EVIDENCE_BORDER = (39, 51, 65)
_EVIDENCE_TEXT = (235, 241, 248)
_EVIDENCE_MUTED = (149, 163, 181)
_EVIDENCE_GAIN = (101, 228, 215)
_EVIDENCE_NEUTRAL = (244, 187, 113)
_EVIDENCE_HIGHLIGHT = (27, 43, 52)
_EVIDENCE_STUDIES = ('studyforrest', 'natview')
_EVIDENCE_NAMES = {'studyforrest': 'StudyForrest', 'natview': 'NATVIEW Monkey1'}


def _evidence_number(value):
    if type(value) not in (int, float) or not isfinite(value):
        raise ValueError('Expected a finite numerical result')
    return float(value)


def _evidence_studyforrest(data):
    roi = next(row for row in data['rois'] if str(row['id']) == '53')
    metrics = roi['metrics']
    delta = roi['delta']
    baseline = _evidence_number(metrics['video']['r'])
    synchronized = _evidence_number(metrics['gaze']['r'])
    shifted = _evidence_number(metrics['shifted']['r'])
    supported = delta.get('supported') is True
    total = int(roi['n'])
    return {
        'scope': f'Right intracalcarine cortex / {total} people',
        'baseline_label': 'Video features',
        'baseline': f'{baseline:.3f}',
        'with_gaze': f'{synchronized:.3f}',
        'verdict': 'Gaze helped here' if supported else 'No clear gaze gain',
        'supported': supported,
        'detail': f'Shifted gaze {shifted:.3f}  /  corrected q {_evidence_number(delta["q"]):.4f}',
    }


def _evidence_natview(data):
    primary = data['primary']
    metrics = primary['pearson_r']
    baseline = _evidence_number(metrics['calibrated_tribe'])
    synchronized = _evidence_number(metrics['tribe_aligned_gaze'])
    shifted = _evidence_number(metrics['tribe_shifted_gaze'])
    low, high = (_evidence_number(value) for value in primary['aligned_vs_calibrated_bootstrap_ci95'])
    significance = _evidence_number(primary['paired_both_controls_p'])
    supported = significance < .05 and synchronized > max(baseline, shifted)
    people = int(data['n_participants'])
    parcels = int(primary['parcel_count'])
    return {
        'scope': f'{parcels} visual parcels / {people} people',
        'baseline_label': 'Calibrated TRIBE',
        'baseline': f'{baseline:.5f}',
        'with_gaze': f'{synchronized:.5f}',
        'verdict': 'Gaze helped here' if supported else 'No clear gaze gain',
        'supported': supported,
        'detail': f'Gain 95% CI [{low:+.3f}, {high:+.3f}]  /  p {significance:.3f}',
    }


def _evidence_rows(rect):
    x, y, w, h = rect
    top = y + 43
    mid = top + (h - 74) // 2
    return ((x, top, w, mid - top), (x, mid, w, h + y - mid - 31))


def _evidence_text(canvas, text, x, y, color, size, width=None, bold=1):
    if width is not None:
        while size > .38 and day34_text_width(text, size, bold) > width:
            size -= .02
    day34_label(canvas, text, x, y, size, color, bold)


class RecordingEvidencePanel:
    def __init__(self, asset_folder, natview_path=None):
        folder = Path(asset_folder)
        self.paths = {
            'studyforrest': folder / 'studyforrest_comparison.json',
            'natview': folder / 'recording_natview.json' if natview_path is None else Path(natview_path),
        }
        self.data = {}
        self.signatures = {}
        self.next_check = 0.

    def sync(self):
        now = monotonic()
        if now < self.next_check:
            return
        self.next_check = now + 1.
        for key, loader in zip(_EVIDENCE_STUDIES, (_evidence_studyforrest, _evidence_natview)):
            path = self.paths[key]
            try:
                stat = path.stat()
                signature = (stat.st_ino, stat.st_mtime_ns, stat.st_size)
                if self.signatures.get(key) != signature:
                    self.signatures[key] = signature
                    self.data[key] = loader(json.loads(path.read_text(encoding='utf-8')))
            except OSError:
                self.signatures.pop(key, None)
                self.data.pop(key, None)
            except (KeyError, TypeError, ValueError, StopIteration):
                self.data.pop(key, None)

    @staticmethod
    def hit_test(rect, x, y):
        for key, (left, top, width, height) in zip(_EVIDENCE_STUDIES, _evidence_rows(rect)):
            if left <= x < left + width and top <= y < top + height:
                return key
        return None

    def draw(self, canvas, rect=EVIDENCE_RECT, selected=None):
        self.sync()
        x, y, w, h = rect
        cv2.rectangle(canvas, (x, y), (x + w - 1, y + h - 1), _EVIDENCE_INK, -1)
        cv2.rectangle(canvas, (x, y), (x + w - 1, y + h - 1), _EVIDENCE_BORDER, 1)
        _evidence_text(canvas, 'Public fMRI evidence', x + 12, y + 22, _EVIDENCE_TEXT, .55, w - 24, 2)
        _evidence_text(canvas, 'Held-out prediction fit / Pearson r', x + 12, y + 37, _EVIDENCE_MUTED, .41, w - 24)
        for key, row in zip(_EVIDENCE_STUDIES, _evidence_rows(rect)):
            self._draw_row(canvas, key, row, selected == key)
        footer_y = y + h - 31
        cv2.line(canvas, (x + 7, footer_y), (x + w - 8, footer_y), _EVIDENCE_BORDER, 1)
        details = self.data.get(selected)
        if details is not None:
            footer = details['detail']
        elif selected in _EVIDENCE_STUDIES:
            footer = 'No statistical details available'
        else:
            footer = 'Select a study for the statistical check'
        _evidence_text(canvas, footer, x + 12, y + h - 11, _EVIDENCE_MUTED, .43, w - 24)

    def _draw_row(self, canvas, key, rect, selected):
        x, y, w, h = rect
        result = self.data.get(key)
        accent = _EVIDENCE_GAIN if result and result['supported'] else _EVIDENCE_NEUTRAL
        cv2.line(canvas, (x + 7, y), (x + w - 8, y), _EVIDENCE_BORDER, 1)
        if selected:
            cv2.rectangle(canvas, (x + 5, y + 2), (x + w - 6, y + h - 2), _EVIDENCE_HIGHLIGHT, -1)
            cv2.line(canvas, (x + 6, y + 4), (x + 6, y + h - 4), accent, 2)
        left = x + 12
        _evidence_text(canvas, _EVIDENCE_NAMES[key], left, y + 17, _EVIDENCE_TEXT, .48, w - 24, 2)
        if result is None:
            _evidence_text(canvas, 'Report unavailable', left, y + 44, _EVIDENCE_MUTED, .45, w - 24)
            return
        verdict = result['verdict']
        verdict_width = day34_text_width(verdict, .42, 2)
        _evidence_text(canvas, verdict, round(x + w - verdict_width - 12), y + 17, accent, .42, bold=2)
        _evidence_text(canvas, result['scope'], left, y + 32, _EVIDENCE_MUTED, .41, w - 24)
        other = x + w // 2 + 8
        _evidence_text(canvas, result['baseline_label'], left, y + 49, _EVIDENCE_MUTED, .42, other - left - 8)
        _evidence_text(canvas, '+ synchronized gaze', other, y + 49, _EVIDENCE_MUTED, .42, w - (other - x) - 12)
        _evidence_text(canvas, result['baseline'], left, y + 70, _EVIDENCE_TEXT, .68, bold=2)
        cv2.arrowedLine(canvas, (other - 38, y + 63), (other - 16, y + 63), _EVIDENCE_MUTED,
                        1, cv2.LINE_AA, tipLength=.28)
        _evidence_text(canvas, result['with_gaze'], other, y + 70, accent, .68, bold=2)

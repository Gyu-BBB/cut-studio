import io
import json
import unittest
import zipfile

from mogrt_inspect import inspect


def samples():
    def localized(text):
        return {'strDB': [{'localeString': 'en_US', 'str': text}]}
    return {'authorApp': 'aefx', 'apiVersion': '1.5', 'capsuleName': 'Sample',
            'clientControls': [
                {'type': 6, 'uiName': localized('Title'), 'id': 'title', 'value': localized('Hello')},
                {'type': 2, 'uiName': localized('Color Choice'), 'id': 'color', 'value': 2, 'min': 1, 'max': 6},
                {'type': 11, 'uiName': localized('Spreadsheet'), 'id': 'table', 'value': {'rows': []}}],
            'usedFontsLocalized': {'en_US': ['Sample Font']}, 'usedEffects': ['Sample Blur'],
            'usedFileTypes': ['.csv'], 'usedCompRenderers': ['Sample Renderer']}


def container(data=None):
    target = io.BytesIO()
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as zip_f:
        zip_f.writestr('project.aegraphic', b'ordinary placeholder - never opened')
        if data is not None:
            zip_f.writestr('definition.json', json.dumps(data, ensure_ascii=False))
    return target.getvalue()


class MogrtInspectionTest(unittest.TestCase):
    def test_data_only_report(self):
        result = inspect(container(samples()))
        self.assertEqual(result['mode'], 'metadata-only')
        self.assertEqual(result['controls'], [
            {'label': 'Title', 'type': 6, 'kind': 'text', 'value': 'Hello'},
            {'label': 'Color Choice', 'type': 2, 'kind': 'slider', 'value': 2, 'min': 1, 'max': 6},
            {'label': 'Spreadsheet', 'type': 11, 'kind': 'unsupported'}])
        self.assertEqual(result['fonts'], ['Sample Font'])
        self.assertEqual(result['fileTypes'], ['.csv'])

    def test_ordinary_missing_metadata_or_other_version(self):
        for raw in (container(), container(samples()|{'apiVersion':'2.0'}),
                    container(samples()|{'authorApp':'ppro'}), b'not a zip'):
            with self.subTest(raw=raw[:8]), self.assertRaises(ValueError):
                inspect(raw)

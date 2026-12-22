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

    def test_api17_declaration_only_color(self):
        d=samples()|{'apiVersion':'1.7'}
        c={'type':4,'id':'color-true','uiName':d['clientControls'][0]['uiName'],'value':[.9,.7,.8,.5]}
        d['clientControls'].append(c)
        color=inspect(container(d))['controls'][-1]
        self.assertEqual(color,{'label':'Title','type':4,'kind':'declared-color','rgba':[.9,.7,.8,.5],'swatch':'#e6b3cc'})
        self.assertEqual(inspect(container(d|{'apiVersion':'1.5'}))['controls'][-1]['kind'],'unsupported')
        for value in ([],[0,0,0],[0,0,-1,1],[0,0,0,1.1],[0,0,True,1]):
            c['value']=value
            with self.assertRaises(ValueError):
                inspect(container(d))

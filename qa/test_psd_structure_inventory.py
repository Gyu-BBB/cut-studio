import struct
import unittest
from psd_io import HEADER,encode_rgb_psd
from psd_report import inspect,blocked


def packed(payload):
    return struct.pack('>I',len(payload))+payload


def tagged(key,payload):
    return b'8BIM'+key+packed(payload)+bytes(len(payload)%2)


def document(tags=(),count=1,tail=b''):
    records=[];channels=[]
    for i in range(count):
        # A benign one-pixel preview record; only public format prefixes
        # are used for marker checks, without embedded assets/descriptors.
        channel=b'\0\0\x80'
        record=struct.pack('>iiiiH',0,0,1,1,3)+b''.join(
            struct.pack('>hI',kind,len(channel)) for kind in (0,1,2))
        extra=packed(b'')+packed(b'')+b'\1x\0\0'+b''.join(tags)
        records.append(record+b'8BIMnorm\xff\0\0\0'+packed(extra))
        channels.append(channel*3)
    layer_data=struct.pack('>h',count)+b''.join(records+channels);layer_data+=bytes(len(layer_data)%2)
    merged=encode_rgb_psd(2,2,bytes((10,20,30,255))*4)
    return merged[:HEADER.size+8]+packed(packed(layer_data)+packed(b'')+tail)+merged[HEADER.size+12:]


class PSDStructureTests(unittest.TestCase):
    def test_count_unique_records_even_after_warning_display_cap(self):
        placed=tagged(b'SoLd',b'soLD'+struct.pack('>II',4,16)+bytes(8))
        reference=tagged(b'PlLd',b'plcL'+struct.pack('>I',3)+bytes(89))
        vector=tagged(b'vmsk',struct.pack('>II',3,0))
        report=inspect(document((placed,reference,vector),70),16)
        self.assertEqual(report['structureInventory'],{'scope':'primary_checked','layersChecked':70,
            'counts':{'text':0,'smartObject':70,'rasterMask':0,'vectorMask':70}})
        self.assertEqual(len(report['issues']),64)
        self.assertGreater(report['omitted'],0)
        self.assertTrue(blocked(report))

    def test_markers_not_claimed_for_global_or_unknown_text_data(self):
        unknown=tagged(b'Txt2',b'format-side metadata')
        linked=tagged(b'lnk2',b'document resource label')
        report=inspect(document((unknown,),tail=linked),16)
        inventory=report['structureInventory']
        self.assertEqual(inventory['scope'],'partial')
        self.assertEqual(inventory['layersChecked'],1)
        self.assertEqual(sum(inventory['counts'].values()),0)
        self.assertTrue(blocked(report))

    def test_no_marker_is_not_claim_of_editability(self):
        clean=inspect(document(),16)
        self.assertFalse(blocked(clean))
        self.assertEqual(clean['structureInventory']['scope'],'primary_checked')
        self.assertEqual(sum(clean['structureInventory']['counts'].values()),0)
        precision=bytearray(document());precision[22:24]=struct.pack('>H',16)
        report=inspect(precision,16)
        self.assertTrue(blocked(report))
        self.assertEqual(report['structureInventory'],{'scope':'not_scanned','layersChecked':0,'counts':None})


if __name__=='__main__':unittest.main()

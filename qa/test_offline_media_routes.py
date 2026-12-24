"""Pure inventory/route contracts; no actual tool execution or render."""
import tempfile
from pathlib import Path
import unittest
import offline_media_routes as m

class RuntimeRoutes(unittest.TestCase):
    def test_exact_listing_patterns(self):
        self.assertEqual(m.parse_listing('encoder','Encoders:\n V..... = Video\n V....D h264_videotoolbox H264\n A..... aac Audio\n'),{'encoder':{'h264_videotoolbox','aac'}})
        self.assertEqual(m.parse_listing('demuxer','Formats:\n D  mov,mp4,m4a,3gp MOV\n'),{'demuxer':{'mov','mp4','m4a','3gp'}})
        self.assertEqual(m.parse_listing('muxer','Formats:\n E  mp4 MOV\n'),{'muxer':{'mp4'}})
        self.assertEqual(m.parse_listing('filter','Filters:\n TSC scale V->V\n ... sine |->A\n'),{'filter':{'scale','sine'}})
        self.assertEqual(m.parse_listing('protocol','Supported file protocols:\nInput:\n  file\n  pipe\nOutput:\n  file\n'),{'protocolIn':{'file','pipe'},'protocolOut':{'file'}})
        with self.assertRaises(ValueError):m.parse_listing('encoder','No Encoders:\n V..... h264_videotoolbox\n')
        with self.assertRaises(ValueError):m.parse_listing('protocol','Supported file protocols:\nInput:\n  file\n')

    def test_hardware_inventory_does_not_enable_launch_or_derivatives(self):
        rows=m.plan({'encoder':{'h264_videotoolbox','aac'},'decoder':{'h264','aac','prores','pcm_s24le'},
                     'filter':{'scale','color','sine'},'demuxer':{'mov'},'muxer':{'mp4'},
                     'protocolIn':{'file','pipe'},'protocolOut':{'file','pipe'},'inputDevice':{'lavfi'}})
        self.assertEqual(rows['explicitOrdinaryMp4HardwareExport']['status'],'namedComponentsListed')
        self.assertFalse(rows['explicitOrdinaryMp4HardwareExport']['executionVerified'])
        self.assertEqual(rows['explicitShortMp4HardwareProxy']['status'],'namedComponentsListed')
        for route in ('currentLauncherQuick','currentLauncherSmoke','ordinaryMp4SoftwareExport','standardMp4Proxy','proresPcmMovPreview'):
            self.assertEqual(rows[route]['missing'],['encoder:libx264'])
        self.assertEqual(rows['softwareHevcExport']['missing'],['encoder:libx265'])
        self.assertEqual(rows['pqHlgSdrConversion']['missing'],['filter:zscale','filter:tonemap','encoder:libx264'])

    def test_unknown_listing_is_not_missing_or_ready(self):
        rows=m.plan({'encoder':{'aac'}})
        self.assertEqual(rows['standardMp4Proxy']['status'],'blockedByUnlistedComponent')
        self.assertIn('decoder:h264',rows['standardMp4Proxy']['unknown'])
        self.assertEqual(rows['titles']['status'],'inventoryUnknown')
        self.assertFalse(rows['titles']['missing'])

    def test_explicit_pair_inspection_and_failed_query(self):
        with tempfile.TemporaryDirectory() as root:
            root=Path(root).resolve()
            for name in ('ffmpeg','ffprobe'):
                path=root/name;path.touch();path.chmod(0o700)
            calls=[]
            def runner(args):
                calls.append(args)
                if args[-1]=='-version':return Path(args[0]).name+' version fixture\n'
                if args[-1]=='-encoders':return 'Encoders:\n V..... h264_videotoolbox VT\n A..... aac AAC\n'
                if args[-1]=='-muxers':return 'Formats:\n E  mp4 MOV\n'
                if args[-1]=='-protocols':return 'Supported file protocols:\nInput:\n file\nOutput:\n file\n'
                raise ValueError('fixture query failure')
            r=m.inspect(str(root),runner)
            self.assertEqual(r['inventoryQueriesFailed'],['decoder','filter','demuxer','inputDevice'])
            self.assertTrue(all(Path(x[0]).parent==root for x in calls))
            self.assertEqual(len(calls),9)
            self.assertFalse(r['hardwareOnlyLaunchImplemented'])
            self.assertTrue(r['hardwareProxyImplemented'])
            self.assertFalse(r['editorStarted'])
            self.assertFalse(r['mediaEncoded'])
            self.assertFalse(r['independentRuntimeVerified'])
            self.assertEqual(r['routes']['explicitOrdinaryMp4HardwareExport']['status'],'namedComponentsListed')

if __name__=='__main__':unittest.main()

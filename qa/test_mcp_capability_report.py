"""Compare the stated catalog with actual pinned SDK stdio servers."""
import asyncio
import json
from pathlib import Path
import tempfile
import unittest

from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession, PRIVATE_PATH, stdio_client
from mcp_capability_report import FLAG, TOOL

OPEN_MEDIA_FLAGS={
    '--approve-audio-plugin-selection','--approve-psd-bottom-first-preview','--approve-psd-bottom-first-export',
    '--approve-chunk-checkpoint-status','--approve-chunk-checkpoint-action',
    '--approve-fixed-vst3-extended-copy','--approve-fixed-vst3-parameter-copy','--approve-fixed-vst3-copy','--approve-strict-frei0r-video-copy','--approve-psd-pixel-layers','--approve-psd-vector-rectangle','--approve-psd-visible-title-copy',
    '--approve-kdenlive-stock-stack-copy', '--approve-native-visual-preset-import-copy',
    '--approve-atn-posterize','--approve-vfr-frame-map', '--approve-offline-source-readiness','--approve-offline-assembly-readiness','--approve-premiere-preset-diagnostic','--approve-premiere-preset-reference',
    '--approve-abr-layout',
    '--approve-psd16-source-layer',
    '--approve-psb-composite-import',
    '--approve-psd-composite-import',
    '--approve-stamp-clone-copy',
    '--approve-brush-dab-add-copy',
    '--approve-still-psd-export',
    '--approve-three-layer-psd','--approve-hidden-layer-psd',
    '--approve-brush-dab-remove-copy',
    '--approve-region-rectangle-fill-copy',
    '--approve-aaf-offline-export',
    '--approve-aaf-offline-import',
    '--approve-fcp7-relink-import',
    '--approve-fcp7-title-gain',
    '--approve-fcp7-relink-export',
    '--approve-native-output-preset',
    '--approve-proxy-original-render', '--approve-proxy-selection','--approve-package-roundtrip-audit',
    '--approve-vector-rectangle-bounds-copy',
    '--approve-png-sequence',
    '--approve-native-hdr-proof', '--approve-still-icc-proof', '--approve-multicam-timecode-sync', '--approve-multicam-audio-sync','--approve-proxy-batch','--approve-short-proxy','--approve-preview-recovery',
    '--approve-range-render', '--approve-range-render-job', '--approve-loudness-range-render-job',
    '--approve-native-stabilization','--approve-native-mask-track','--approve-native-similarity-track','--approve-native-polygon-track','--approve-frame-rgb-parade', '--approve-frame-luma-waveform', '--approve-frame-histogram', '--approve-clip-waveform', '--approve-source-thumbnail', '--approve-project-package',
    '--approve-effect-package-policy',
    '--approve-project-migration-summary','--approve-migration-acceptance',
    '--approve-video-import', '--approve-png-import', '--approve-audio-import', '--approve-ase-palette', '--approve-pat-layout', '--approve-grd-preview', '--approve-cube-diagnostics','--approve-visual-preset-batch','--approve-premiere-uxp-manifest','--approve-photoshop-uxp-manifest','--approve-mogrt-declarations','--approve-psd-structure',
    '--approve-solid-fill-color-copy','--approve-linked-raster-source-copy',
}


class CapabilityReportQA(unittest.TestCase):
    def test_report_schema_validates_all_mode_records_before_startup(self):
        from pydantic import TypeAdapter
        from mcp_capability_report import CapabilityReport, capability_report
        report=TypeAdapter(CapabilityReport).validate_python(capability_report())
        import ast
        from pathlib import Path
        tree=ast.parse(Path(__file__).read_text())
        fn=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef)
                and n.name=='test_real_mode_catalog_matches_tools_list_without_assets_or_projects')
        args_node=next(n.value for n in ast.walk(fn) if isinstance(n,ast.Assign)
                       and any(isinstance(t,ast.Name) and t.id=='args' for t in n.targets))
        approval_flags={ast.literal_eval(k) for k in args_node.keys}
        expected=next(n.args[1].right for n in ast.walk(fn)
                      if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute)
                      and n.func.attr=='assertEqual' and len(n.args)>=2
                      and isinstance(n.args[1],ast.BinOp) and isinstance(n.args[1].op,ast.BitOr)
                      and isinstance(n.args[1].right,ast.Set))
        no_approval_flags={FLAG if isinstance(k,ast.Name) and k.id=='FLAG' else ast.literal_eval(k)
                           for k in expected.elts}
        self.assertEqual(approval_flags & no_approval_flags,set())
        self.assertEqual({m['startupFlag'] for m in report['availableModes']},approval_flags | no_approval_flags)
        self.assertEqual({m['startupFlag'] for m in report['availableModes'] if m['requiresExactOperatorApproval']},approval_flags)
        modes={entry['startupFlag']:entry for entry in report['availableModes']}
        self.assertEqual(modes['--approve-video-import']['access'],'approved_video_import_only')
        self.assertTrue(modes['--approve-video-import']['requiresExactOperatorApproval'])
        self.assertTrue(modes['--approve-video-import']['opensMedia'])
        source=modes['--approve-source-technical']
        self.assertEqual(source['access'],'read_only')
        self.assertTrue(source['requiresExactOperatorApproval'])
        self.assertFalse(source['opensMedia'])
        self.assertEqual({flag for flag,row in modes.items() if row['opensMedia']},OPEN_MEDIA_FLAGS)

    def test_real_mode_catalog_matches_tools_list_without_assets_or_projects(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            for sub in ('projects','media','recovery','fractional-projects-v1','mcp-render-output','mcp-package-output','mcp-media-import','hdr10-originals','mask-extent-projects-v1'):
                (root/sub).mkdir(mode=0o700)
            rev='sha256:'+'0'*64
            # Non-persisted placeholders: constructors validate shape only; no
            # approved tools are called. Every host starts with no media/project.
            args={
                '--approve-sync-ripple-trim-copy':('project','clip','v1','12','["a1"]',rev),
                '--approve-ripple-trim-copy':('project','clip','v1','12',rev),
                '--approve-ripple-delete-copy':('project','clip','v1',rev),
                '--approve-cross-track-move-copy':('project','clip','v1','v2','30',rev),
                '--approve-track-order-copy':('project','v1','v2','up',rev),
                '--approve-media-bin-assign-copy':('project','asset','folder',rev),
                '--approve-png-sequence':('1'*32,'24','["'+'2'*64+'","'+'3'*64+'"]'),
                '--approve-psd-bottom-first-preview':('a'*32,'1'*64),
                '--approve-psd-bottom-first-export':('a'*32,'1'*64,'2'*64),
                '--approve-psd-visible-title-copy':('a'*32,'1'*64),
                '--approve-psd-vector-rectangle':('a'*32,'1'*64),
                '--approve-psd-pixel-layers':('a'*32,'1'*64),
                '--approve-psd16-source-layer':('a'*32,'1','1'*64),
                '--approve-psb-composite-import':('a'*32,'1'*64),
                '--approve-psd-composite-import':('a'*32,'1'*64),
                '--approve-png-import':('1'*32,'2'*64),
                '--approve-project-migration-summary':('1'*32,'2'*64),
                '--approve-migration-acceptance':('1'*32,'2'*64,'3'*64,'4'*64),
                '--approve-mlt-elementary-plan':('1'*32,'2'*64),
                '--approve-mlt-native-profile-plan':('1'*32,'2'*64),
                '--approve-premiere-native-inventory':('1'*32,'2'*64),
                '--approve-premiere-native-timing':('1'*32,'2'*64),
                '--approve-premiere-xml-comparison':('1'*32,'2'*64),
                '--approve-premiere-uxp-manifest':('1'*32,'2'*64),
                '--approve-mogrt-declarations':('1'*32,'2'*64),
                '--approve-psd-structure':('1'*32,'2'*64),
                '--approve-photoshop-uxp-manifest':('1'*32,'2'*64),
                '--approve-visual-preset-batch':('1'*32,'2'*64),
                '--enable-frei0r-video-capability':(),
                '--approve-fixed-vst3-extended-copy':('1'*32,'2'*64,'2','-','-'),
                '--approve-fixed-vst3-parameter-copy':('1'*32,'2'*64,'2','-','-'),
                '--approve-fixed-vst3-copy':('1'*32,'2'*64,'-','-'),
                '--approve-strict-frei0r-video-copy':('project','clip','v1','asset',rev,'1'*64),
                '--approve-effect-package-policy':('1'*32,'2'*64),
                '--approve-effect-package-manifest':('demo.effect','2'*64),
                '--approve-cube-diagnostics':('1'*32,'2'*64),
                '--approve-grd-preview':('1'*32,'2'*64),
                '--approve-premiere-preset-diagnostic':('1'*32,'2'*64),
                '--approve-premiere-preset-reference':('1'*32,'2'*64),
                '--approve-atn-posterize':('1'*32,'2'*64),
                '--approve-audio-plugin-selection':('1'*32,'vst3','Fixture.vst3','2'*64),
                '--approve-offline-assembly-readiness':('1'*32,'2'*64),
                '--approve-offline-source-readiness':('1'*32,'2'*64),
                '--approve-abr-layout':('1'*32,'2'*64),
                '--approve-pat-layout':('1'*32,'2'*64),
                '--approve-ase-palette':('1'*32,'2'*64),
                '--approve-audio-import':('1'*32,'2'*64),
                '--approve-snap-placement':('project','clip','v1',rev),
                '--approve-brush-pressure':('project','clip','v1','1',rev),
                '--approve-bounded-cut-preflight':('project',rev),
                '--approve-4k-output-plan':('project',rev),
                '--approve-shuttle-plan':('project',rev),
                '--approve-mask-track-report':('project','clip','v1',rev),
                '--approve-speed-curve-map':('project','clip','v1',rev),
                '--approve-vfr-frame-map':('project','clip','asset',rev,'1'*64),
                '--approve-long-output-plan':('project',rev,'hevc','native','native'),
                '--approve-chunk-checkpoint-status':('a'*32,'b'*32,'1'*64,'2'*64),
                '--approve-chunk-checkpoint-action':('a'*32,'b'*32,'1'*64,'2'*64,'step'),
                '--approve-mask-extent-plan':('a'*32,'b'*32,'1','2'*64),
                '--approve-source-technical':('project','asset',rev),
                '--approve-preview-recovery':('project','asset',rev,'1'*64),
                '--approve-aaf-offline-export':('a'*32,'fixture','sha256:'+'1'*64,'video','2'*64,'audio','3'*64),
                '--approve-aaf-offline-import':('a'*32,'1'*64,'video','2'*64,'audio','3'*64),
                '--approve-fcp7-relink-import':('a'*32,'asset','1'*64,'2'*64),
                '--approve-fcp7-title-gain':('a'*32,'project','asset',rev,'1'*64,__import__('mcp_approved_fcp7_title_audio').TITLE_SHA),
                '--approve-fcp7-relink-export':('project','asset',rev,'1'*64),
                '--approve-native-output-preset':('a'*32,'project','asset',rev,'1'*64,'2'*64),
                '--approve-proxy-selection':('project','asset',rev,'1'*64,'2'*64),
                '--approve-package-roundtrip-audit':('1'*32,'2'*64,'3'*64,'4'*64),
                '--approve-proxy-original-render':('project','asset','1','4',rev,'1'*64,'2'*64),
                '--approve-proxy-batch':('project',rev,'asset','1'*64,'second','2'*64),
                '--approve-short-proxy':('project','asset',rev,'1'*64),
                '--approve-video-import':('1'*32,'2'*64),
                '--approve-offline-fcpxml-export':('project',rev),
                '--approve-edl-export':('project',rev),
                '--approve-project-package':('project',rev,'asset','1'*64),
                '--approve-new-project':('720p30',),
                '--approve-track-insert-copy':('project','audio',rev),
                '--approve-audio-crossfade-copy':('project','left','right','a1','5','gain',rev),
                '--approve-clip-dialogue-cleanup-copy':('project','clip','a1',rev,'{"dehum":{"enabled":true,"frequency":60},"deesser":{"enabled":true,"frequency":6500,"threshold":-20,"depth":8}}'),
                '--approve-clip-noise-reduction-copy':('project','clip','a1',rev,'{"enabled":true,"threshold":-36,"depth":12}'),
                '--approve-clip-limiter-copy':('project','clip','a1',rev,'{"enabled":true,"ceiling":-12}'),
                '--approve-clip-compressor-copy':('project','clip','a1',rev,'{"enabled":true,"threshold":-22,"ratio":4,"attack":8,"release":75}'),
                '--approve-clip-audio-eq-copy':('project','clip','a1',rev,'{"enabled":true,"bands":[{"frequency":250,"q":1,"gain":6},{"frequency":1000,"q":1.25,"gain":-8},{"frequency":4000,"q":1.5,"gain":3.5}]}'),
                '--approve-video-clip-retime-copy':('project','clip','v1',rev,'{"mode":"speed","rate_percent":125}'),
                '--approve-export-range-marks-copy':('project','1','8',rev),
                '--approve-av-assembly-copy':('project',rev,'{"video_track_id":"v1","audio_track_id":"a1","destination_start_frame":0,"shots":[{"source_slot":1,"source_in_frame":0,"source_out_frame_exclusive":1}],"pcm_source_slot":2,"pcm_source_in_sample":0,"pcm_source_out_sample_exclusive":1600}'),
                '--approve-pcm-placement-copy':('project','a1','1','0','1600','0',rev),
                '--scope-native-fractional-clock':('f'*32,'0'*64),
                '--scope-native-nested-structure':('nest-native-fixture','0'*64),
                '--approve-native-recovery-copy':('project','a'*32+'-project',rev,rev),
                '--scope-apple-au-capability':('project',rev,'eq'),
                '--scope-portrait-output-plan':('project',rev,'mp4','30'),
                '--scope-project-effect-review':('project',rev),
                '--approve-missing-media-relink-copy':('project','offline-asset','replacement',rev),
                '--approve-av-detach-copy':('project','clip','v1','{"timeline_start_frame":0,"source_in_frame":3,"source_out_frame_exclusive":12}',rev),
                '--approve-three-point-insert-copy':('project','v1','1','{"source_in_frame":null,"source_out_frame_exclusive":12,"sequence_in_frame":24,"sequence_out_frame_exclusive":30}',rev),
                '--approve-source-insert-copy':('project','v1','12','{"source_slot":1,"source_in_frame":0,"source_out_frame_exclusive":6}',rev),
                '--approve-shot-sequence-copy':('project','v1','0',rev,'[{"source_slot":1,"source_in_frame":0,"source_out_frame_exclusive":1}]'),
                '--approve-trim-history-copy':('before','after','clip','track',rev,rev,'undo'),
                '--approve-split-history-copy':('before','after','clip','right','track','6',rev,rev,'undo'),
                '--approve-split-tail-copy':('project','clip','6','12',rev),
                '--approve-mixed-transaction-copy':('project',rev,'{"cuts":[{"op":"delete","clip_id":"omit"}],"properties":[{"op":"opacity","clip_id":"clip","track_id":"v1","opacity_percent":24}]}'),
                '--approve-property-batch-copy':('project',rev,'[{"op":"opacity","clip_id":"clip","track_id":"v1","opacity_percent":24}]'),
                '--approve-reduce-batch-copy':('project',rev,'[{"op":"delete","clip_id":"clip"}]'),
                '--approve-split-copy':('project','clip','2',rev),
                '--approve-trim-copy':('project','clip','2','7',rev),
                '--approve-move-copy':('project','clip','v1','7',rev),
                '--approve-duplicate-copy':('project','clip','v1','7',rev),
                '--approve-color-controls-copy':('project','clip','v1','120','0',rev),
                '--approve-highlight-glow-copy':('project','clip','v1','58','12','130',rev),
                '--approve-position-bezier-copy':('project','clip','v1','0','0','20','80',rev),
                '--approve-rotation-keys-copy':('project','clip','v1','-36','42',rev),
                '--approve-native-polygon-track':('project','clip','v1',rev,'1'*64,'[[18,30],[56,34],[50,62],[37,55],[24,62]]'),
                '--approve-native-similarity-track':('project','clip','v1',rev,'1'*64),
                '--approve-native-mask-track':('project','clip','v1',rev,'1'*64),
                '--approve-native-stabilization':('project','clip','v1',rev,'1'*64),
                '--approve-silent-reverse-copy':('project','clip','v1',rev),
                '--approve-scale-keys-copy':('project','clip','v1','20','45',rev),
                '--approve-track-alpha-add-copy':('project','clip','v1','matte','v2',rev),
                '--approve-compound-mask-add-copy':('project','clip','v1','[[[20,20,20,20,20,20],[80,20,80,20,80,20],[45,75,45,75,45,75]],[[25,25,25,25,25,25],[82,25,82,25,82,25],[45,78,45,78,45,78]]]',rev),
                '--approve-polygon-mask-add-copy':('project','clip','v1','[[20,20],[80,20],[45,75]]',rev),
                '--approve-privacy-mosaic-add-copy':('project','clip','v1','25','25','50','50','15',rev),
                '--approve-edge-crop-copy':('project','clip','v1','10','20','15','25',rev),
                '--approve-mask-geometry-copy':('project','clip','v1','60','45','45','55',rev),
                '--approve-chroma-key-copy':('project','clip','v1','#00ff00','28','16','40',rev),
                '--approve-gaussian-blur-copy':('project','clip','v1','12','3',rev),
                '--approve-static-grain-copy':('project','clip','v1','80','97',rev),
                '--approve-directional-blur-copy':('project','clip','v1','65','42',rev),
                '--approve-mask-feather-copy':('project','clip','v1','28',rev),
                '--approve-lens-amount-copy':('project','clip','v1','-24',rev),
                '--approve-effect-order-copy':('project','clip','v1','swap_adjacent_pair',rev),
                '--approve-group-rgb-copy':('project','owner','second','target','30','-20','10',rev),
                '--approve-group-brightness-copy':('project','owner','second','target','40',rev),
                '--approve-rgb-curve-midpoint-copy':('project','clip','v1','red','73',rev),
                '--approve-posterize-levels-copy':('project','clip','v1','5',rev),
                '--approve-lut-detach-copy':('project','clip','v1','a'*64,rev),
                '--approve-sharpen-amount-copy':('project','clip','v1','125',rev),
                '--approve-sdr-white-balance-copy':('project','clip','v1','-20','34',rev),
                '--approve-sdr-exposure-copy':('project','clip','v1','-12',rev),
                '--approve-title-alignment-copy':('project','clip','v1','right',rev),
                '--approve-srt-import-copy':('project','new_caption_track','sha256:'+'0'*64,rev),
                '--approve-kdenlive-stock-stack-copy':('1'*32,'2'*64,'project','clip','v1',rev),
                '--approve-native-visual-preset-import-copy':('1'*32,'2'*64,'project','clip','v1',rev),
                '--approve-native-visual-preset-release':('project','clip','v1',rev,'7'),
                '--approve-native-visual-preset':('project','clip','v1',rev),
                '--approve-three-layer-psd':('project','0','["'+'1'*64+'","'+'2'*64+'","'+'3'*64+'"]',rev),
                '--approve-hidden-layer-psd':('project','0','["'+'1'*64+'","'+'2'*64+'","'+'3'*64+'"]',rev),
                '--approve-still-psd-export':('project','0',json.dumps(['0'*64]),rev),
                '--approve-srt-export':('project','all_caption_tracks',rev),
                '--approve-caption-style-copy':('project','v1',rev,'{"font_size_px":64,"x_percent":60,"y_percent":30,"line_spacing_px":17,"color_hex":"#00ff00","alignment":"left"}'),
                '--approve-title-motion-recipe-copy':('project','clip','v1','lower','36',rev),
                '--approve-linked-raster-source-copy':('project','clip','v1','asset','0'*64,rev),
                '--approve-vector-rectangle-bounds-copy':('project','clip','v1','{"x":2500,"y":2500,"width":2500,"height":2500}',rev),
                '--approve-stamp-clone-copy':('project','clip','v1','80','90','240','90','16','0'*64,rev),
                '--approve-brush-dab-add-copy':('project','clip','v1','640','360','#00ff00','48','0'*64,rev),
                '--approve-brush-dab-remove-copy':('project','clip','v1','1','0'*64,rev),
                '--approve-region-rectangle-fill-copy':('project','clip','v1','{"x":2500,"y":2500,"width":5000,"height":5000}','#219bea','0'*64,rev),
                '--approve-solid-fill-color-copy':('project','clip','v1','#219bea',rev),
                '--approve-title-text-copy':('project','clip','v1','sha256:'+'0'*64,rev),
                '--approve-title-spacing-copy':('project','clip','v1','34',rev),
                '--approve-image-outline-width-copy':('project','clip','v1','12',rev),
                '--approve-layer-blend-mode-copy':('project','clip','v1','multiply',rev),
                '--approve-title-font-availability':('project','clip','v1',rev),
                '--approve-title-font-copy':('project','clip','v1','Georgia',rev),
                '--approve-title-size-copy':('project','clip','v1','112',rev),
                '--approve-title-color-copy':('project','clip','v1','#0a22ff',rev),
                '--approve-audio-fades-copy':('project','clip','a1','3','6',rev),
                '--approve-motion-match-copy':('project','clip','v1','old','12','12','0',rev),
                '--approve-color-dip-copy':('project','clip','v1','old','6','dipBlack',rev),
                '--approve-spatial-transition-copy':('project','clip','v1','old','6','pushLeft',rev),
                '--approve-wipe-copy':('project','clip','v1','old','6','wipeLeft',rev),
                '--approve-dissolve-copy':('project','clip','v1','old','6',rev),
                '--approve-video-fades-copy':('project','clip','v1','3','6',rev),
                '--approve-motion-split-copy':('project','clip','v1','9',rev),
                '--approve-position-ease-copy':('project','clip','v1','easeIn',rev),
                '--approve-brightness-keys-copy':('project','clip','v1','-20','30',rev),
                '--approve-opacity-keys-copy':('project','clip','v1','20','80',rev),
                '--approve-position-keys-copy':('project','clip','v1','30','40','70','60',rev),
                '--approve-clip-position-copy':('project','clip','v1','25','70',rev),
                '--approve-clip-rotation-copy':('project','clip','v1','-73',rev),
                '--approve-clip-scale-copy':('project','clip','v1','73',rev),
                '--approve-clip-brightness-copy':('project','clip','v1','-23',rev),
                '--approve-clip-opacity-copy':('project','clip','v1','73',rev),
                '--approve-clip-volume-copy':('project','clip','a1','140',rev),
                '--approve-track-rename-copy':('project','v1',rev,'"Title"'),
                '--approve-track-lock-copy':('project','a1','true',rev),
                '--approve-track-mute-copy':('project','a1','true',rev),
                '--approve-track-solo-copy':('project','a1','true',rev),
                '--approve-track-gain-copy':('project','a1','-65',rev),
                '--approve-slide-copy':('project','left','center','right','v1','-2',rev),
                '--approve-roll-copy':('project','left','right','v1','-2',rev),
                '--approve-slip-copy':('project','clip','v1','-2',rev),
                '--approve-marker-omit-copy':('project','marker','2',rev),
                '--approve-marker-move-copy':('project','marker','2',rev),
                '--approve-marker-copy':('project','2','plain',rev),
                '--approve-delete-copy':('project','clip','v1',rev),
                '--approve-loudness-range-render-job':('project','2','7',rev,'-16','-3'),
                '--approve-range-render-job':('project','2','7','mp4',rev),
                '--approve-range-render':('project','2','7','mp4',rev),
                '--approve-multicam-fixed-audio':('project','group','audio',rev),
                '--approve-multicam-insert-copy':('project','v1','{"startFrame":0,"durationFrames":5,"angles":[{"assetId":"a","offsetFrame":0},{"assetId":"b","offsetFrame":0}],"switches":[{"frame":0,"angle":1},{"frame":2,"angle":2}]}',rev),
                '--approve-multicam-angle-copy':('project','clip','v1','2',rev),
                '--approve-native-hdr-proof':('project','asset',rev,'1'*64,'2'*64),
                '--approve-still-icc-proof':('project','asset',rev,'1'*64),
                '--approve-multicam-timecode-sync':('project','a','1'*64,'b','2'*64,rev),
                '--approve-multicam-audio-sync':('project','a','1'*64,'b','2'*64,rev),
                '--approve-multicam-alignment':('project','group',rev),
                '--approve-frame-rgb-parade':('project','2','asset',rev,'1'*64),
                '--approve-frame-luma-waveform':('project','2','asset',rev,'1'*64),
                '--approve-frame-histogram':('project','2','asset',rev,'1'*64),
                '--approve-clip-waveform':('project','clip','asset','2','7',rev,'1'*64),
                '--approve-source-thumbnail':('project','v1','2','asset','2',rev,'1'*64),
            }

            async def inventory(*flags):
                async with stdio_client(parameters(root,*flags)) as (recv,send):
                    async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                        await client.initialize()
                        return {t.name:t for t in (await client.list_tools()).tools}

            async def run():
                default=await inventory()
                self.assertNotIn(TOOL,default)
                self.assertTrue(all(t.annotations.read_only_hint for t in default.values()))
                async with stdio_client(parameters(root,FLAG)) as (recv,send):
                    async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                        await client.initialize()
                        reply=await client.call_tool(TOOL,{})
                        self.assertFalse(reply.is_error,reply)
                        report=reply.structured_content
                        self.assertNotIn(str(root),reply.model_dump_json())
                        self.assertEqual(report['schemaVersion'],1)
                        self.assertEqual(report['transport'],'local_stdio')
                        self.assertTrue(report['catalogOnly'])
                        self.assertFalse(report['grantsApproval'])
                        self.assertTrue(report['modesAreExclusive'])
                        self.assertEqual(set(report['defaultTools']),set(default))
                        bad=await client.call_tool(TOOL,{'file':PRIVATE_PATH})
                        self.assertTrue(bad.is_error,bad)
                        msg=bad.model_dump_json()
                        self.assertIn('INVALID_CAPABILITY_REPORT_ARGUMENTS',msg)
                        self.assertNotIn(PRIVATE_PATH,msg)

                rows={m['startupFlag']:m for m in report['availableModes']}
                self.assertEqual(set(rows),set(args)|{
                    FLAG,
                    '--enable-workspace-plan','--enable-workspace-resize','--enable-command-catalog','--enable-effect-browser','--enable-locale-catalog','--enable-shortcut-profile','--enable-shortcut-route','--enable-dirty-guard','--enable-workspace-topology',
                    '--enable-transition-catalog',
                    '--enable-analysis-window',
                    '--enable-av-detach-preview',
                    '--enable-three-point-insert-preview',
                    '--enable-source-insert-preview',
                    '--enable-shot-sequence-preview',
                    '--enable-pcm-placement-preview',
                    '--enable-av-assembly-preview',
                    '--enable-export-range-marks-preview',
                    '--enable-video-clip-retime-preview',
                    '--enable-track-insert-preview',
                    '--enable-track-order-preview',
                    '--enable-cross-track-move-preview',
                    '--enable-sync-ripple-trim-preview',
                    '--enable-ripple-trim-preview',
                    '--enable-ripple-delete-preview',
                    '--enable-clip-audio-eq-preview',
                    '--enable-clip-compressor-preview',
                    '--enable-clip-limiter-preview','--enable-clip-noise-reduction-preview','--enable-clip-dialogue-cleanup-preview',
                    '--enable-multicam-insert-preview',
                    '--enable-multicam-angle-preview',
                    '--enable-audio-crossfade-preview',
                    '--enable-frame-addresses',
                    '--enable-source-status',
                    '--enable-range-compatibility',
                    '--enable-range-plan',
                    '--enable-split-copy-approval-preview',
                    '--enable-marker-placement-preview',
                    '--enable-marker-move-preview',
                    '--enable-marker-omission-preview',
                    '--enable-slip-preview',
                    '--enable-roll-preview',
                    '--enable-slide-preview',
                    '--enable-track-gain-preview',
                    '--enable-track-solo-preview',
                    '--enable-track-mute-preview',
                    '--enable-track-rename-preview',
                    '--enable-track-lock-preview',
                    '--enable-clip-volume-preview',
                    '--enable-clip-opacity-preview',
                    '--enable-clip-brightness-preview',
                    '--enable-clip-scale-preview',
                    '--enable-clip-rotation-preview',
                    '--enable-clip-position-preview',
                    '--enable-position-keys-preview',
                    '--enable-opacity-keys-preview',
                    '--enable-brightness-keys-preview',
                    '--enable-position-ease-preview',
                    '--enable-motion-split-preview',
                    '--enable-audio-fades-preview',
                    '--enable-video-fades-preview',
                    '--enable-dissolve-preview',
                    '--enable-wipe-preview',
                    '--enable-spatial-transition-preview',
                    '--enable-color-dip-preview',
                    '--enable-motion-match-preview',
                    '--enable-title-size-preview',
                    '--enable-title-alignment-preview',
                    '--enable-srt-import-preview',
                    '--enable-native-visual-preset-preview',
                    '--enable-still-psd-export-preview',
                    '--enable-srt-export-preview',
                    '--enable-caption-style-preview',
                    '--enable-title-motion-recipe-preview',
                    '--enable-linked-raster-source-preview',
                    '--enable-vector-rectangle-bounds-preview',
                    '--enable-stamp-clone-preview',
                    '--enable-brush-dab-add-preview',
                    '--enable-brush-dab-remove-preview',
                    '--enable-region-rectangle-fill-preview',
                    '--enable-solid-fill-color-preview',
                    '--enable-title-text-preview',
                    '--enable-title-spacing-preview',
                    '--enable-title-font-preview',
                    '--enable-sdr-exposure-preview',
                    '--enable-image-outline-width-preview',
                    '--enable-layer-blend-mode-preview',
                    '--enable-directional-blur-preview','--enable-static-grain-preview','--enable-gaussian-blur-preview',
                    '--enable-chroma-key-preview','--enable-mask-geometry-preview','--enable-edge-crop-preview','--enable-privacy-mosaic-add-preview','--enable-polygon-mask-add-preview','--enable-compound-mask-add-preview','--enable-track-alpha-add-preview','--enable-scale-keys-preview','--enable-silent-reverse-preview','--enable-rotation-keys-preview','--enable-position-bezier-preview','--enable-highlight-glow-preview',
                    '--enable-color-controls-preview',
                    '--enable-sdr-white-balance-preview',
                    '--enable-effect-order-preview',
                    '--enable-group-brightness-preview','--enable-group-rgb-preview',
                    '--enable-rgb-curve-midpoint-preview','--enable-sharpen-amount-preview','--enable-lut-detach-preview','--enable-posterize-levels-preview',
                    '--enable-lens-amount-preview',
                    '--enable-mask-feather-preview',
                    '--enable-title-color-preview',
                    '--enable-property-batch-preview',
                    '--enable-mixed-transaction-preview',
                })
                self.assertEqual(len(rows),len(report['availableModes']))
                blank_mode=rows['--approve-new-project']
                self.assertEqual(blank_mode['access'],'approved_new_project_only')
                self.assertEqual(blank_mode['additionalTools'],['apply_approved_new_project'])
                self.assertNotIn('apply_approved_new_project',default)
                for flag,row in rows.items():
                    observed=await inventory(flag,*args.get(flag,()))
                    extra=set(row['additionalTools'])
                    self.assertEqual(set(observed),extra if flag in {'--approve-psd-bottom-first-preview','--approve-psd-bottom-first-export','--approve-mlt-elementary-plan','--approve-mlt-native-profile-plan','--approve-mask-extent-plan','--approve-fixed-vst3-copy','--approve-fixed-vst3-parameter-copy','--approve-fixed-vst3-extended-copy','--approve-audio-plugin-selection','--approve-offline-assembly-readiness','--approve-chunk-checkpoint-status','--approve-chunk-checkpoint-action'} else set(default)|extra,flag)
                    self.assertEqual(row['requiresExactOperatorApproval'],flag in args,flag)
                    self.assertTrue(all(not t.annotations.open_world_hint for t in observed.values()),flag)
                    self.assertEqual(row['opensMedia'],flag in OPEN_MEDIA_FLAGS,flag)
                    self.assertEqual({n for n in extra if not observed[n].annotations.read_only_hint},
                        {n for n in extra if n.startswith('apply_') or n in {'render_approved_range','start_approved_range_render_job','cancel_approved_range_render_job','render_approved_proxy_original','export_approved_fcp7_relink','import_approved_fcp7_relink','import_approved_psd_composite','import_approved_psd_pixel_layers','queue_approved_proxy_batch','start_approved_proxy_batch','cancel_approved_proxy_batch_item','import_approved_aaf_offline','export_approved_aaf_offline','import_approved_psb_composite','render_approved_output_preset','export_approved_psd16_source_layer','export_approved_fcp7_title_gain','export_approved_three_layer_psd','export_approved_hidden_layer_psd','export_approved_psd_bottom_first_pair'}},flag)
                    if flag!=FLAG:
                        self.assertNotIn(TOOL,observed)
                gaps={r['area']:r['coverage'] for r in report['coreCoverage']}
                for key in ('live_edit_and_history',
                            'full_editor_feature_parity','remote_agent_and_provider_integration'):
                    self.assertEqual(gaps[key],'unavailable')
                self.assertEqual(gaps['native_project_creation'],'bounded')
                self.assertEqual(gaps['portable_project_export'],'bounded')
                self.assertEqual(gaps['native_video_import'],'bounded')
                self.assertEqual(gaps['short_native_proxy_generation'],'bounded')
                self.assertEqual(gaps['original_render_with_proxy'],'bounded')
                self.assertEqual(gaps['native_source_technical_inspection'],'bounded')
                self.assertEqual(gaps['ordinary_speed_curve_map'],'bounded')
                self.assertEqual(gaps['native_png_import'],'bounded')
                self.assertEqual(gaps['native_small_png_sequence'],'bounded')
                self.assertEqual(gaps['native_media_bin_assignment'],'bounded')
                self.assertEqual(gaps['marker_edit'],'bounded')
                self.assertEqual(gaps['native_track_rename'],'bounded')
                self.assertEqual(gaps['native_track_lock'],'bounded')
                self.assertEqual(gaps['native_protected_nested_structure'],'bounded')
                self.assertEqual(gaps['native_autosave_recovery_copy'],'bounded')
                self.assertEqual(gaps['native_project_recovery_effect_diagnostics'],'bounded')
                self.assertEqual(gaps['native_missing_media_relink'],'bounded')
                self.assertEqual(gaps['native_av_detach'],'bounded')
                self.assertEqual(gaps['native_three_point_insert'],'bounded')
                self.assertEqual(gaps['native_source_insert'],'bounded')
                self.assertEqual(gaps['native_sync_ripple_trim'],'bounded')
                self.assertEqual(gaps['single_track_ripple_trim'],'bounded')
                self.assertEqual(gaps['single_track_ripple_delete'],'bounded')
                self.assertEqual(gaps['cross_track_clip_move'],'bounded')
                self.assertEqual(gaps['empty_track_reorder'],'bounded')
                self.assertEqual(gaps['empty_track_insertion'],'bounded')
                self.assertEqual(gaps['ordinary_audio_crossfade'],'bounded')
                self.assertEqual(gaps['ordinary_clip_dialogue_cleanup'],'bounded')
                self.assertEqual(gaps['ordinary_clip_noise_reduction'],'bounded')
                self.assertEqual(gaps['ordinary_clip_limiter'],'bounded')
                self.assertEqual(gaps['ordinary_clip_compressor'],'bounded')
                self.assertEqual(gaps['ordinary_clip_audio_eq'],'bounded')
                self.assertEqual(gaps['ordinary_sdr_grade_exposure'],'bounded')
                self.assertEqual(gaps['ordinary_sdr_white_balance'],'bounded')
                self.assertEqual(gaps['ordinary_sharpen_amount'],'bounded')
                self.assertEqual(gaps['ordinary_lut_detach'],'bounded')
                self.assertEqual(gaps['ordinary_posterize_levels'],'bounded')
                self.assertEqual(gaps['ordinary_lens_amount'],'bounded')
                self.assertEqual(gaps['ordinary_mask_feather'],'bounded')
                self.assertEqual(gaps['ordinary_directional_blur'],'bounded')
                self.assertEqual(gaps['ordinary_static_grain'],'bounded')
                self.assertEqual(gaps['ordinary_gaussian_blur'],'bounded')
                self.assertEqual(gaps['ordinary_chroma_key'],'bounded')
                self.assertEqual(gaps['ordinary_mask_geometry'],'bounded')
                self.assertEqual(gaps['ordinary_edge_crop'],'bounded')
                self.assertEqual(gaps['ordinary_privacy_mosaic_add'],'bounded')
                self.assertEqual(gaps['ordinary_polygon_mask_add'],'bounded')
                self.assertEqual(gaps['ordinary_scale_keys'],'bounded')
                self.assertEqual(gaps['ordinary_silent_reverse'],'bounded')
                self.assertEqual(gaps['ordinary_native_stabilization'],'bounded')
                self.assertEqual(gaps['ordinary_rotation_keys'],'bounded')
                self.assertEqual(gaps['ordinary_position_bezier'],'bounded')
                self.assertEqual(gaps['ordinary_highlight_glow'],'bounded')
                self.assertEqual(gaps['ordinary_color_controls'],'bounded')
                self.assertEqual(gaps['ordinary_video_retime'],'bounded')
                self.assertEqual(gaps['render_job_control'],'bounded')
                self.assertEqual(gaps['source_frame_pixels'],'proof_only')
                self.assertEqual(gaps['range_render_and_receipt'],'proof_only')
            asyncio.run(run())
            for folder in root.iterdir():
                self.assertEqual(list(folder.iterdir()),[])

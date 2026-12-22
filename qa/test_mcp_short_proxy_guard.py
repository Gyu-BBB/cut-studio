"""Cheap decoder-free check of proxy publication when app and MCP jobs race."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import server


class ShortProxyGuard(unittest.TestCase):
    def test_native_proxy_cannot_replace_an_existing_regular_proxy(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); source=root/'clip.mp4'; source.write_bytes(b'tiny fixture')
            final=root/'clip.proxy.mp4'
            job={'state':'queued'}
            def completed(args,**_):
                Path(args[-1]).write_bytes(b'new-native-proxy'*100)
                final.write_bytes(b'already-published')
                return type('Complete',(),{'returncode':0})()
            with patch.object(server,'MEDIA',root),patch.object(server,'PROXY_TASKS',{'clip':job}), \
                 patch.object(server,'read_asset',return_value=({},source)), \
                 patch.object(server.long_proxy_clock,'candidate',return_value=False), \
                 patch.object(server.subprocess,'run',side_effect=completed):
                server.render_proxy('clip',job)
            self.assertEqual(job['state'],'complete')
            self.assertEqual(final.read_bytes(),b'already-published')
            self.assertEqual({p.name for p in root.iterdir()},{source.name,final.name})


if __name__=='__main__':
    unittest.main()

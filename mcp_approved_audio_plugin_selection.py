"""Verify one operator-staged exact AU/VST3 package selection, not execution."""
import os
import plistlib
import sys
from xml.parsers.expat import ExpatError

import audio_plugin_selection as native
from mcp_approved_render import _private
from mcp_approved_video_import import DIGEST, TOKEN
from mcp_read_store import DIR_FLAGS, ProjectStore, ReadFault


class ApprovedAudioPluginSelectionStore(ProjectStore):
    def __init__(self, root, approval):
        token, kind, name, digest = approval
        if (type(token) is not str or not TOKEN.fullmatch(token)
                or type(digest) is not str or not DIGEST.fullmatch(digest)
                or type(kind) is not str or kind not in native.preflight.FORMATS):
            raise ReadFault("INVALID_AUDIO_PLUGIN_SELECTION_APPROVAL")
        try:
            name = native.preflight._component(name)
            folder, suffix = native.preflight.FORMATS[kind]
            if not name.lower().endswith(suffix):
                raise ValueError()
        except (ValueError, TypeError, UnicodeError):
            raise ReadFault("INVALID_AUDIO_PLUGIN_SELECTION_APPROVAL") from None
        super().__init__(root, pin_media_import=True)
        if not _private(self._media_import_fd):
            self.close()
            raise ReadFault("AUDIO_PLUGIN_SELECTION_ROOT_NOT_PRIVATE")
        self._approval = (token, kind, name, digest)

    @staticmethod
    def _require(ok):
        if not ok:
            raise ReadFault("AUDIO_PLUGIN_SELECTION_INVALID_OR_CHANGED")

    def assess(self, approval_id):
        return self._assess(approval_id, static_loader=False)

    def assess_static_loader(self, approval_id):
        """Local explicit CLI only; not a new MCP route or host approval."""
        return self._assess(approval_id, static_loader=True)

    def _assess(self, approval_id, *, static_loader):
        token, kind, name, digest = self._approval
        if approval_id != token:
            raise ReadFault("AUDIO_PLUGIN_SELECTION_NOT_APPROVED")
        with self._lock:
            try:
                self._require(sys.platform == "darwin" and _private(self._media_import_fd))
                stage_name = token + ".plugin-selection"
                stage = os.open(stage_name, DIR_FLAGS, dir_fd=self._media_import_fd)
                try:
                    stage_stamp = native.stamp(os.fstat(stage))
                    folder, _ = native.preflight.FORMATS[kind]
                    # Only the explicit staged package: no installed-library
                    # lookup or arbitrary-sibling inventory.
                    self._require(_private(stage) and os.listdir(stage) == [folder])
                    package = os.open(folder, DIR_FLAGS, dir_fd=stage)
                    try:
                        package_stamp = native.stamp(os.fstat(package))
                        self._require(_private(package) and os.listdir(package) == [name])
                        if static_loader:
                            self._require(kind == "vst3")
                            # Keep the existing metadata-only MCP path usable
                            # independently of the optional static CLI module.
                            from audio_plugin_static_loader import StaticLoaderFault
                            try:
                                receipt = native.prepare_at(stage, kind, name, digest, private=True, static_loader=True)
                            except StaticLoaderFault as exc:
                                raise ReadFault(str(exc)) from None
                        else:
                            receipt = native.prepare_at(stage, kind, name, digest, private=True)
                        self._require(receipt["state"] == "matched")
                        self._require(native.stamp(os.stat(folder,dir_fd=stage,follow_symlinks=False)) == package_stamp)
                        self._require(native.stamp(os.stat(stage_name,dir_fd=self._media_import_fd,follow_symlinks=False)) == stage_stamp)
                    finally:
                        os.close(package)
                finally:
                    os.close(stage)
                if static_loader:
                    return {**receipt["staticLoader"], "inventoryMatched": True,
                            "privateStaging": True, "format": kind}
                return {
                    "kind": "approved_audio_plugin_selection",
                    "format": kind,
                    "fileCount": receipt["fileCount"],
                    "totalFileBytes": receipt["totalFileBytes"],
                    "architectures": receipt["architectures"],
                    "arm64HeaderPresent": receipt["arm64HeaderPresent"],
                    "inventoryMatched": True,
                    "privateStaging": True,
                    "workerExecuted": False,
                    "signatureVerified": False,
                    "runtimeDependenciesVerified": False,
                    "extendedAttributesIncluded": False,
                    "hostingEnabled": False,
                    "projectWritten": False,
                }
            except ReadFault:
                raise
            except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError,
                    UnicodeError, plistlib.InvalidFileException, ExpatError):
                raise ReadFault("AUDIO_PLUGIN_SELECTION_INVALID_OR_CHANGED") from None

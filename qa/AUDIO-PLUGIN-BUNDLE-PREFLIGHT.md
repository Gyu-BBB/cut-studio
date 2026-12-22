# Installed macOS AU / VST3 bundle metadata

Cut Studio can inspect one explicitly named bundle in the machine-wide macOS
audio plug-in location. Run locally only after selecting the installed bundle:

```sh
python3 -I -B audio_plugin_preflight.py au 'Chosen.component'
python3 -I -B audio_plugin_preflight.py vst3 'Chosen.vst3'
```

This reads only the selected bundle's Info.plist and main Mach-O headers in
the standard Components or VST3 folder under /Library/Audio/Plug-Ins. It reports
the relative location, short/build version fields if recognized, main binary
size in bytes (not total bundle size), and arm64/x86_64 architecture families.
It rejects absent and unsupported formats, without listing installed bundles or
searching the account's Library. It does not follow symbolic links or read
resources, preset state, plug-in factories or other binaries.

**Not** a hosting, preset-import, scan-on-launch, signature, ABI, component
availability, Rosetta, or security validation feature. A metadata match is
neither an authorization nor evidence that the bundle can load, process audio
or restore state. AUv3 app extensions, other architectures, encrypted/protected
contents and arbitrary user-selected paths are outside this scope. This command
does not load a plug-in, save an allowlist, mutate project configuration, or
contact a service.

Primary references: [Apple bundle structure](https://developer.apple.com/go/?id=bundle-structure),
[Apple CFBundleExecutable](https://developer.apple.com/documentation/bundleresources/information-property-list/cfbundleexecutable),
[Apple XNU Mach-O loader](https://github.com/apple-oss-distributions/xnu/blob/main/EXTERNAL_HEADERS/mach-o/loader.h),
[Apple XNU fat wrapper](https://github.com/apple-oss-distributions/xnu/blob/main/EXTERNAL_HEADERS/mach-o/fat.h),
and [Steinberg VST3 bundle format](https://steinbergmedia.github.io/vst3_dev_portal/pages/Technical%2BDocumentation/Locations%2BFormat/Plugin%2BFormat.html).

Opt-in test compiles non-plugin, ordinary test objects in a temporary directory,
places them in disposable AU and VST3 bundle layouts and verifies arm64 and
universal architecture reads against the installed lipo utility. It neither
installs a fixture nor reads or loads any vendor bundle.

```sh
PYTHONPATH=. CUT_STUDIO_QA_COMPILE_PLUGIN_HEADERS=1 \
  nice -n 18 python3 -B qa/test_audio_plugin_preflight.py -v
```

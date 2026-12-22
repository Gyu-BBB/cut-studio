// App-owned optional helper: concrete Apple AUDynamicsProcessor, no enumeration or supplied plug-in code.
import AVFoundation
import AudioToolbox
import Darwin
import Foundation

private let frameLimit = 480_000
private let frameBytes = 8 // two interleaved little-endian Float32 channels
private let block: AVAudioFrameCount = 512

private enum Failure: Error { case contract, engine }

// Apple reports 256 samples at 48 kHz on the supported offline path.
private let expectedLatency = 256

private func process(_ args: [String]) throws -> Data {
    guard args.count == 5, args[0] == "--frames", args[2] == "--threshold-db",
          let count = Int(args[1]), (1...frameLimit).contains(count),
          let threshold = Int(args[3]), [-15, -25, -35].contains(threshold),
          args[4] == "--render"
    else { throw Failure.contract }

    let byteCount = count * frameBytes
    var pcm = Data()
    while pcm.count < byteCount {
        guard let bytes = try FileHandle.standardInput.read(upToCount: byteCount - pcm.count), !bytes.isEmpty
        else { throw Failure.contract }
        pcm.append(bytes)
    }
    if let extra = try FileHandle.standardInput.read(upToCount: 1), !extra.isEmpty { throw Failure.contract }
    guard let format = AVAudioFormat(commonFormat: .pcmFormatFloat32, sampleRate: 48_000,
                                     channels: 2, interleaved: false),
          let input = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: AVAudioFrameCount(count + expectedLatency)),
          let signal = input.floatChannelData,
          let output = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: block)
    else { throw Failure.engine }
    input.frameLength = AVAudioFrameCount(count + expectedLatency)
    try pcm.withUnsafeBytes { buf in
        for i in 0..<count {
            for ch in 0..<2 {
                let word = buf.loadUnaligned(fromByteOffset: frameBytes * i + ch * 4, as: UInt32.self)
                let x = Float(bitPattern: UInt32(littleEndian: word))
                guard x.isFinite, abs(x) <= 1 else { throw Failure.contract }
                signal[ch][i] = x
            }
        }
    }

    for i in count..<(count + expectedLatency) {
        signal[0][i] = 0
        signal[1][i] = 0
    }

    // No AudioComponentFindNext or user-supplied component description.
    let description = AudioComponentDescription(componentType: kAudioUnitType_Effect,
          componentSubType: kAudioUnitSubType_DynamicsProcessor,
          componentManufacturer: kAudioUnitManufacturer_Apple, componentFlags: 0, componentFlagsMask: 0)
    let effect = AVAudioUnitEffect(audioComponentDescription: description)
    let identity = effect.auAudioUnit.componentDescription
    guard identity.componentType == description.componentType, identity.componentSubType == description.componentSubType,
          identity.componentManufacturer == description.componentManufacturer
    else { throw Failure.engine }
    let values: [(AudioUnitParameterID, Float)] = [
        (kDynamicsProcessorParam_Threshold, Float(threshold)),
        (kDynamicsProcessorParam_HeadRoom, 5),
        (kDynamicsProcessorParam_ExpansionRatio, 1),
        (kDynamicsProcessorParam_ExpansionThreshold, -60),
        (kDynamicsProcessorParam_AttackTime, 0.001),
        (kDynamicsProcessorParam_ReleaseTime, 0.05),
        (kDynamicsProcessorParam_OverallGain, 0)
    ]
    for (parameter, value) in values {
        var readback: AudioUnitParameterValue = .nan
        guard AudioUnitSetParameter(effect.audioUnit, parameter, kAudioUnitScope_Global, 0, value, 0) == noErr,
              AudioUnitGetParameter(effect.audioUnit, parameter, kAudioUnitScope_Global, 0, &readback) == noErr,
              readback == value
        else { throw Failure.engine }
    }

    let engine = AVAudioEngine()
    let player = AVAudioPlayerNode()
    engine.attach(player)
    engine.attach(effect)
    engine.connect(player, to: effect, format: format)
    engine.connect(effect, to: engine.mainMixerNode, format: format)
    try engine.enableManualRenderingMode(.offline, format: format, maximumFrameCount: block)
    guard engine.isInManualRenderingMode, engine.manualRenderingMode == .offline
    else { throw Failure.engine }
    player.scheduleBuffer(input)
    try engine.start()
    player.play()
    let delay = effect.auAudioUnit.latency * format.sampleRate
    guard delay.isFinite, abs(delay - Double(expectedLatency)) < 0.000001
    else { throw Failure.engine }
    defer { player.stop(); engine.stop() }

    var result = Data()
    result.reserveCapacity(byteCount)
    var remaining = count + expectedLatency
    var discard = expectedLatency
    while remaining > 0 {
        let size = AVAudioFrameCount(min(remaining, Int(block)))
        let status = try engine.renderOffline(size, to: output)
        guard status == .success, output.frameLength == size, let rendered = output.floatChannelData
        else { throw Failure.engine }
        let skip = min(discard, Int(size))
        discard -= skip
        for i in skip..<Int(size) {
            for ch in 0..<2 {
                let x = rendered[ch][i]
                guard x.isFinite, x >= -1, x < 1 else { throw Failure.engine }
                var word = x.bitPattern.littleEndian
                withUnsafeBytes(of: &word) { result.append(contentsOf: $0) }
            }
        }
        remaining -= Int(size)
    }
    guard discard == 0, result.count == byteCount else { throw Failure.engine }
    return result
}

do {
    let pcm = try process(Array(CommandLine.arguments.dropFirst()))
    try FileHandle.standardOutput.write(contentsOf: pcm)
    exit(0)
} catch Failure.contract {
    exit(64)
} catch {
    exit(74)
}

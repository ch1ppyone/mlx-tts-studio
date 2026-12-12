import AVFoundation
import Dia2Core
import Foundation
import MLX

struct Request: Decodable {
    let weights: String
    let text: String
    let output: String
    let seed: UInt64?
    let maxDuration: Int?
    let referenceAudio: String?
    let referenceText: String?
}

func writeWav(_ samples: [Float], rate: Int, to url: URL) throws {
    var data = Data()
    func u32(_ value: UInt32) { withUnsafeBytes(of: value.littleEndian) { data.append(contentsOf: $0) } }
    func u16(_ value: UInt16) { withUnsafeBytes(of: value.littleEndian) { data.append(contentsOf: $0) } }
    data.append(contentsOf: "RIFF".utf8); u32(UInt32(36 + samples.count * 2))
    data.append(contentsOf: "WAVEfmt ".utf8); u32(16); u16(1); u16(1)
    u32(UInt32(rate)); u32(UInt32(rate * 2)); u16(2); u16(16)
    data.append(contentsOf: "data".utf8); u32(UInt32(samples.count * 2))
    for value in samples { u16(UInt16(bitPattern: Int16(max(-1, min(1, value)) * 32767))) }
    try data.write(to: url, options: .atomic)
}

func readReference(_ path: String) throws -> [Float] {
    let file = try AVAudioFile(forReading: URL(fileURLWithPath: path))
    guard file.fileFormat.sampleRate == 24_000 else {
        throw NSError(domain: "StudioDia2", code: 1, userInfo: [NSLocalizedDescriptionKey: "Reference must be 24 kHz"])
    }
    let format = AVAudioFormat(commonFormat: .pcmFormatFloat32, sampleRate: 24_000,
                              channels: file.fileFormat.channelCount, interleaved: false)!
    let buffer = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: AVAudioFrameCount(file.length))!
    try file.read(into: buffer)
    let channels = Int(format.channelCount)
    return (0..<Int(buffer.frameLength)).map { i in
        (0..<channels).reduce(Float(0)) { $0 + buffer.floatChannelData![$1][i] } / Float(channels)
    }
}

do {
    let request = try JSONDecoder().decode(Request.self, from: FileHandle.standardInput.readDataToEndOfFile())
    MLX.Memory.cacheLimit = 512 * 1024 * 1024
    let started = Date()
    let model = try await Dia2Model.load(directory: URL(fileURLWithPath: request.weights))
    var config = Dia2GenerationConfig()
    config.maxContextSteps = min(1500, max(64, Int(Double(request.maxDuration ?? 120) * 12.5)))
    var prefix: Dia2PrefixPlan? = nil
    if let reference = request.referenceAudio, let transcript = request.referenceText {
        let samples = try readReference(reference)
        let words = Dia2WordTiming.estimate(transcript: transcript, audio: samples, sampleRate: 24_000)
        prefix = model.prefixPlan(s1: Dia2Voice(audio: samples, words: words), s2: nil)
    }
    let result = try model.generate(request.text, config: config, prefix: prefix,
                                    sampler: Dia2RandomSampler(seed: request.seed ?? 7))
    try writeWav(result.waveform, rate: result.sampleRate, to: URL(fileURLWithPath: request.output))
    let stats: [String: Any] = ["duration": Double(result.waveform.count) / Double(result.sampleRate),
        "seconds": Date().timeIntervalSince(started), "memoryGB": Double(MLX.Memory.peakMemory) / 1e9,
        "sampleRate": result.sampleRate, "frames": result.frames]
    let encoded = try JSONSerialization.data(withJSONObject: stats, options: [.sortedKeys])
    print("TTS_STUDIO_RESULT " + String(decoding: encoded, as: UTF8.self))
} catch {
    FileHandle.standardError.write(Data(("Dia2: " + String(describing: error) + "\n").utf8))
    exit(1)
}

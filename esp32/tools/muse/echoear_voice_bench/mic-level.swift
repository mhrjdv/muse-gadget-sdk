import Foundation
import AVFoundation
import Darwin

let auth = AVCaptureDevice.authorizationStatus(for: .audio)
if auth == .notDetermined {
    print("MIC_PERMISSION_PENDING")
    fflush(stdout)
    let permission = DispatchSemaphore(value: 0)
    AVCaptureDevice.requestAccess(for: .audio) { _ in permission.signal() }
    _ = permission.wait(timeout: .now() + 30)
}
guard AVCaptureDevice.authorizationStatus(for: .audio) == .authorized else {
    print("MIC_PERMISSION_UNAVAILABLE")
    exit(2)
}
let engine = AVAudioEngine()
let input = engine.inputNode
let format = input.outputFormat(forBus: 0)
guard format.sampleRate > 0 && format.channelCount > 0 else { exit(3) }
input.installTap(onBus: 0, bufferSize: 480, format: nil) { buffer, t in
    guard let samples = buffer.floatChannelData?.pointee else { return }
    let n = Int(buffer.frameLength)
    guard n > 0 else { return }
    let stride = max(1, Int(format.sampleRate / 50))
    let base = AVAudioTime.seconds(forHostTime: t.hostTime)
    for start in Swift.stride(from: 0, to: n, by: stride) {
        let stop = min(n, start + stride)
        var energy = 0.0
        for j in start..<stop { energy += Double(samples[j]) * Double(samples[j]) }
        let db = 10 * log10(max(1e-12, energy / Double(stop-start)))
        print(String(format: "%.4f %.2f", base + Double(start) / format.sampleRate, db))
    }
    fflush(stdout)
}
try engine.start()
RunLoop.current.run(until: Date().addingTimeInterval(TimeInterval(CommandLine.arguments.dropFirst().first.flatMap(Int.init) ?? 90)))
engine.stop()

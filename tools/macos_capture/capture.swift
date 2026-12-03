// Capture one macOS audio input (for example "BlackHole 2ch") and write it to stdout as
// 16-bit little-endian mono PCM at the requested rate, using AVCaptureSession natively.
//
// Why this exists: ffmpeg's avfoundation input (an x86_64 build under Rosetta here) lost about
// 20% of BlackHole audio in small chunks: 10.5 s of real time gave 8.2 s of audio. Live ATC then
// sounded choppy and fast, and Whisper fell into repetition loops. Writes happen off the capture
// queue, so a slow reader delays output instead of dropping audio.
//
// Usage: atc-capture "<input device name>" [rate]   (rate defaults to 16000)
// Exit codes: 2 device not found, 3 capture could not start, 64 usage.

import AVFoundation
import CoreMedia
import Foundation

signal(SIGPIPE, SIG_IGN)
let arguments = CommandLine.arguments
guard arguments.count >= 2 else {
    FileHandle.standardError.write("usage: atc-capture <input device name> [rate]\n".data(using: .utf8)!)
    exit(64)
}
let wanted = arguments[1]
let rate = arguments.count > 2 ? Double(arguments[2]) ?? 16000 : 16000

func fail(_ message: String, _ code: Int32) -> Never {
    FileHandle.standardError.write("\(message)\n".data(using: .utf8)!)
    exit(code)
}

let devices = AVCaptureDevice.DiscoverySession(deviceTypes: [.microphone, .external], mediaType: .audio,
                                               position: .unspecified).devices
guard let device = devices.first(where: { $0.localizedName == wanted }) else {
    fail("audio input not found: \(wanted). Inputs: \(devices.map(\.localizedName).joined(separator: ", "))", 2)
}

let writer = DispatchQueue(label: "atc-capture.writer")
func emit(_ data: Data) {
    writer.async {
        data.withUnsafeBytes { raw in
            var offset = 0
            while offset < raw.count {
                let written = write(1, raw.baseAddress! + offset, raw.count - offset)
                if written <= 0 { exit(0) }  // The reader went away.
                offset += written
            }
        }
    }
}

final class Sink: NSObject, AVCaptureAudioDataOutputSampleBufferDelegate {
    func captureOutput(_ output: AVCaptureOutput, didOutput sampleBuffer: CMSampleBuffer, from connection: AVCaptureConnection) {
        guard let block = CMSampleBufferGetDataBuffer(sampleBuffer) else { return }
        let length = CMBlockBufferGetDataLength(block)
        var data = Data(count: length)
        let status = data.withUnsafeMutableBytes { raw in
            CMBlockBufferCopyDataBytes(block, atOffset: 0, dataLength: length, destination: raw.baseAddress!)
        }
        if status == kCMBlockBufferNoErr { emit(data) }
    }

    func captureOutput(_ output: AVCaptureOutput, didDrop sampleBuffer: CMSampleBuffer, from connection: AVCaptureConnection) {
        FileHandle.standardError.write("dropped a capture buffer\n".data(using: .utf8)!)
    }
}

let session = AVCaptureSession()
let sink = Sink()
let output = AVCaptureAudioDataOutput()
output.audioSettings = [
    AVFormatIDKey: kAudioFormatLinearPCM, AVSampleRateKey: rate, AVNumberOfChannelsKey: 1,
    AVLinearPCMBitDepthKey: 16, AVLinearPCMIsFloatKey: false, AVLinearPCMIsBigEndianKey: false,
    AVLinearPCMIsNonInterleaved: false,
]
output.setSampleBufferDelegate(sink, queue: DispatchQueue(label: "atc-capture.capture"))
do {
    let input = try AVCaptureDeviceInput(device: device)
    session.beginConfiguration()
    guard session.canAddInput(input), session.canAddOutput(output) else { fail("cannot capture from \(wanted)", 3) }
    session.addInput(input)
    session.addOutput(output)
    session.commitConfiguration()
} catch {
    fail("cannot open \(wanted): \(error)", 3)
}
session.startRunning()
guard session.isRunning else { fail("capture of \(wanted) did not start", 3) }
FileHandle.standardError.write("capturing \(wanted) as \(Int(rate)) Hz mono\n".data(using: .utf8)!)
dispatchMain()

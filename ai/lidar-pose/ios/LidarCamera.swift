import ARKit
import AVFoundation
import CoreImage
import Foundation
import ImageIO

/// Rear camera RGB and unsmoothed LiDAR depth from the very same ARFrame.
/// Keep the USB-C port on the right when looking at the phone screen: all three
/// images stay in ARKit's native, unmirrored sensor coordinates.
final class LidarCamera: NSObject, ARSessionDelegate {
    private let cameraQueue = DispatchQueue(label: "rehearsal.lidar.camera", qos: .userInitiated)
    private let encodeQueue = DispatchQueue(label: "rehearsal.lidar.jpeg", qos: .userInitiated)
    private let context = CIContext(options: [.cacheIntermediates: false])
    private let colorSpace = CGColorSpace(name: CGColorSpace.sRGB) ?? CGColorSpaceCreateDeviceRGB()

    // Only cameraQueue touches capture state.
    private var currentSession: ARSession?
    private var runID: UUID?
    private var onFrame: ((Data) -> Void)?
    private var onError: ((String) -> Void)?
    private var encoding = false
    private var lastTimestamp = -Double.infinity

    func start(onFrame: @escaping (Data) -> Void, onError: @escaping (String) -> Void) {
        cameraQueue.async {
            self.endSession()
            let id = UUID()
            self.runID = id
            self.onFrame = onFrame
            self.onError = onError
            guard ARWorldTrackingConfiguration.supportsFrameSemantics(.sceneDepth) else {
                self.fail("후면 LiDAR를 지원하는 아이폰이나 아이패드가 필요합니다.")
                return
            }
            switch AVCaptureDevice.authorizationStatus(for: .video) {
            case .authorized:
                self.beginSession()
            case .notDetermined:
                AVCaptureDevice.requestAccess(for: .video) { granted in
                    self.cameraQueue.async {
                        guard self.runID == id else { return }
                        if granted {
                            self.beginSession()
                        } else {
                            self.fail("아이폰 설정에서 이 앱의 카메라 접근을 허용하세요.")
                        }
                    }
                }
            default:
                self.fail("아이폰 설정에서 이 앱의 카메라 접근을 허용하세요.")
            }
        }
    }

    func stop() {
        cameraQueue.async { self.endSession() }
    }

    private func beginSession() {
        let session = ARSession()
        session.delegateQueue = cameraQueue
        session.delegate = self
        let configuration = ARWorldTrackingConfiguration()
        configuration.frameSemantics = [.sceneDepth]
        currentSession = session
        session.run(configuration)
    }

    private func endSession() {
        runID = nil
        onFrame = nil
        onError = nil
        lastTimestamp = -Double.infinity
        currentSession?.delegate = nil
        currentSession?.pause()
        currentSession = nil
    }

    private func fail(_ message: String) {
        let report = onError
        endSession()
        DispatchQueue.main.async { report?(message) }
    }

    func session(_ session: ARSession, didFailWithError error: Error) {
        guard session === currentSession else { return }
        fail("카메라를 시작할 수 없습니다. " + error.localizedDescription)
    }

    func sessionWasInterrupted(_ session: ARSession) {
        guard session === currentSession else { return }
        fail("카메라가 일시 중단됐습니다. 앱으로 돌아와 다시 시작하세요.")
    }

    func session(_ session: ARSession, didUpdate frame: ARFrame) {
        guard session === currentSession, let id = runID, !encoding,
              frame.timestamp - lastTimestamp >= 0.099,
              let depth = frame.sceneDepth else { return }
        encoding = true
        lastTimestamp = frame.timestamp
        // Retain only the buffers needed for this single encode, never a queue
        // of ARFrames. New samples drop while the encoder is occupied.
        let rgb = frame.capturedImage
        let intrinsics = frame.camera.intrinsics
        encodeQueue.async {
            let result = autoreleasepool {
                Result { try self.packet(rgb: rgb, depth: depth, intrinsics: intrinsics) }
            }
            self.cameraQueue.async {
                self.encoding = false
                guard self.runID == id else { return }
                switch result {
                case .success(let data): self.onFrame?(data)
                case .failure(let error): self.fail(error.localizedDescription)
                }
            }
        }
    }

    private struct Header: Encodable {
        let width, height: Int
        let fx, fy, cx, cy: Float
        let jpegBytes, depthBytes, confidenceBytes: Int
    }

    private struct FrameError: LocalizedError {
        let errorDescription: String?
        init(_ message: String) { errorDescription = message }
    }

    private func packet(rgb: CVPixelBuffer, depth: ARDepthData,
                        intrinsics: simd_float3x3) throws -> Data {
        let depthMap = depth.depthMap
        let width = CVPixelBufferGetWidth(depthMap)
        let height = CVPixelBufferGetHeight(depthMap)
        let rgbWidth = CVPixelBufferGetWidth(rgb)
        let rgbHeight = CVPixelBufferGetHeight(rgb)
        let scale = min(1, 768 / CGFloat(max(rgbWidth, rgbHeight)))
        let image = CIImage(cvPixelBuffer: rgb).transformed(by: .init(scaleX: scale, y: scale))
        let quality = CIImageRepresentationOption(rawValue: kCGImageDestinationLossyCompressionQuality as String)
        guard let jpeg = context.jpegRepresentation(of: image, colorSpace: colorSpace,
                                                     options: [quality: 0.75]) else {
            throw FrameError("카메라 영상을 JPEG로 변환하지 못했습니다.")
        }

        // DepthFloat32 on supported iOS hardware is little-endian axial metres.
        let depths = try pixels(depthMap, format: kCVPixelFormatType_DepthFloat32,
                                bytesPerPixel: MemoryLayout<Float>.size)
        var confidence = Data()
        if let map = depth.confidenceMap {
            guard CVPixelBufferGetWidth(map) == width, CVPixelBufferGetHeight(map) == height else {
                throw FrameError("깊이 영상과 신뢰도 지도의 크기가 다릅니다.")
            }
            confidence = try pixels(map, format: kCVPixelFormatType_OneComponent8, bytesPerPixel: 1)
        }
        let sx = Float(width) / Float(rgbWidth)
        let sy = Float(height) / Float(rgbHeight)
        let header = Header(width: width, height: height,
                            fx: intrinsics.columns.0.x * sx, fy: intrinsics.columns.1.y * sy,
                            cx: intrinsics.columns.2.x * sx, cy: intrinsics.columns.2.y * sy,
                            jpegBytes: jpeg.count, depthBytes: depths.count, confidenceBytes: confidence.count)
        let metadata = try JSONEncoder().encode(header)
        var length = UInt32(metadata.count).littleEndian
        var data = Data(capacity: 8 + metadata.count + jpeg.count + depths.count + confidence.count)
        data.append(contentsOf: "LDR1".utf8)
        withUnsafeBytes(of: &length) { data.append(contentsOf: $0) }
        data.append(metadata)
        data.append(jpeg)
        data.append(depths)
        data.append(confidence)
        return data
    }

    private func pixels(_ buffer: CVPixelBuffer, format: OSType, bytesPerPixel: Int) throws -> Data {
        guard CVPixelBufferGetPixelFormatType(buffer) == format,
              !CVPixelBufferIsPlanar(buffer),
              CVPixelBufferLockBaseAddress(buffer, .readOnly) == kCVReturnSuccess else {
            throw FrameError("LiDAR 픽셀 버퍼를 읽을 수 없습니다.")
        }
        defer { CVPixelBufferUnlockBaseAddress(buffer, .readOnly) }
        let height = CVPixelBufferGetHeight(buffer)
        let rowBytes = CVPixelBufferGetWidth(buffer) * bytesPerPixel
        let stride = CVPixelBufferGetBytesPerRow(buffer)
        guard let src = CVPixelBufferGetBaseAddress(buffer), rowBytes > 0, height > 0,
              stride >= rowBytes else { throw FrameError("LiDAR 영상의 크기가 올바르지 않습니다.") }
        if stride == rowBytes { return Data(bytes: src, count: rowBytes * height) }
        var output = Data(count: rowBytes * height)
        output.withUnsafeMutableBytes { (buffer: UnsafeMutableRawBufferPointer) in
            guard let dst = buffer.baseAddress else { return }
            for y in 0..<height {
                dst.advanced(by: y * rowBytes).copyMemory(from: src.advanced(by: y * stride),
                                                         byteCount: rowBytes)
            }
        }
        return output
    }
}

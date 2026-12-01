import Foundation

struct PairingAddress {
    let endpoint: URL
    let token: String

    init?(_ input: String) {
        let text = input.trimmingCharacters(in: .whitespacesAndNewlines)
        guard var parts = URLComponents(string: text), parts.scheme?.lowercased() == "http",
              let host = parts.host, Self.isLocalIPv4(host),
              let port = parts.port, (1...65535).contains(port),
              parts.user == nil, parts.password == nil, parts.fragment == nil, parts.query == nil
        else { return nil }

        let segments = parts.percentEncodedPath.split(separator: "/", omittingEmptySubsequences: false)
        guard segments.count == 3, segments[0].isEmpty, segments[1] == "pair" else { return nil }
        let code = String(segments[2])
        let allowed = CharacterSet(charactersIn: "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-")
        guard (1...256).contains(code.utf8.count),
              code.unicodeScalars.allSatisfy(allowed.contains) else { return nil }

        parts.path = "/api/frame"
        guard let url = parts.url else { return nil }
        endpoint = url
        token = code
    }

    private static func isLocalIPv4(_ host: String) -> Bool {
        let labels = host.split(separator: ".", omittingEmptySubsequences: false)
        guard labels.count == 4 else { return false }
        let octets = labels.compactMap { label -> Int? in
            guard let number = Int(label), (0...255).contains(number),
                  String(number) == String(label) else { return nil }
            return number
        }
        guard octets.count == 4 else { return false }
        return octets[0] == 10
            || (octets[0] == 172 && (16...31).contains(octets[1]))
            || (octets[0] == 192 && octets[1] == 168)
            || (octets[0] == 169 && octets[1] == 254)
    }
}

private final class NoRedirects: NSObject, URLSessionTaskDelegate {
    func urlSession(_ session: URLSession, task: URLSessionTask,
                    willPerformHTTPRedirection response: HTTPURLResponse,
                    newRequest request: URLRequest,
                    completionHandler: @escaping (URLRequest?) -> Void) {
        completionHandler(nil)
    }
}

enum UploadEvent {
    case received
    case retry(String)
    case stopped(String)
}

/// The camera calls offer on its capture queue. Slow transfers drop subsequent frames.
final class FrameUploader: @unchecked Sendable {
    private let lock = NSLock()
    private let session: URLSession
    private let request: URLRequest
    private let onEvent: (UploadEvent) -> Void
    private var active = true
    private var inFlight = false
    private var retryAfter = Date.distantPast

    init(address: PairingAddress, onEvent: @escaping (UploadEvent) -> Void) {
        let config = URLSessionConfiguration.ephemeral
        config.allowsCellularAccess = false
        config.waitsForConnectivity = false
        config.timeoutIntervalForRequest = 4
        config.timeoutIntervalForResource = 6
        config.httpMaximumConnectionsPerHost = 1
        config.urlCache = nil
        config.httpCookieStorage = nil
        config.urlCredentialStorage = nil
        config.connectionProxyDictionary = [:]
        session = URLSession(configuration: config, delegate: NoRedirects(), delegateQueue: nil)
        var post = URLRequest(url: address.endpoint)
        post.httpMethod = "POST"
        post.setValue("application/octet-stream", forHTTPHeaderField: "Content-Type")
        post.setValue("Bearer " + address.token, forHTTPHeaderField: "Authorization")
        post.setValue(UUID().uuidString, forHTTPHeaderField: "X-Lidar-Session")
        self.request = post
        self.onEvent = onEvent
    }

    func offer(_ bytes: Data) {
        lock.lock()
        defer { lock.unlock() }
        guard active, !inFlight, Date() >= retryAfter else { return }
        inFlight = true
        session.uploadTask(with: request, from: bytes) { [weak self] _, response, error in
            self?.complete(status: (response as? HTTPURLResponse)?.statusCode, error: error)
        }.resume()
    }

    func stop() {
        lock.lock()
        active = false
        lock.unlock()
        session.invalidateAndCancel()
    }

    private func complete(status: Int?, error: Error?) {
        let event: UploadEvent
        switch (error, status ?? 0) {
        case (nil, 200..<300):
            event = .received
        case (nil, 401), (nil, 403):
            event = .stopped("연결 코드가 만료되었어요. 맥북 화면의 연결 주소를 다시 복사하세요.")
        case (nil, 429):
            event = .retry("맥북이 프레임을 처리하고 있어요. 잠시 후 다시 보냅니다.")
        case (nil, 300..<500):
            event = .stopped("맥북 수신기가 전송을 거절했어요 (HTTP \(status ?? 0)). 앱과 맥북 수신기의 버전을 확인하세요.")
        default:
            event = .retry("맥북에 연결할 수 없어요. 같은 Wi-Fi, 로컬 네트워크 권한과 맥북 수신기를 확인하세요. 자동으로 다시 시도합니다.")
        }
        lock.lock()
        guard active else { lock.unlock(); return }
        inFlight = false
        switch event {
        case .retry: retryAfter = Date().addingTimeInterval(1)
        case .stopped: active = false
        case .received: break
        }
        lock.unlock()
        onEvent(event)
    }
}

import Foundation
import Network

/// On a paired phone usbmuxd forwards the Mac's Connect request to loopback.
/// Each frame is a little-endian UInt32 byte count followed by one LDR1 packet.
final class USBLidarSender {
    static let port: UInt16 = 47363
    private let queue = DispatchQueue(label: "rehearsal.lidar.usb")
    private var listener: NWListener?
    private var peer: NWConnection?
    private var writable = false
    private var sending = false
    private var sentFirstFrame = false
    private var onStatus: ((String) -> Void)?
    private var onError: ((String) -> Void)?

    func start(onStatus: @escaping (String) -> Void, onError: @escaping (String) -> Void) {
        queue.async {
            self.end()
            self.onStatus = onStatus
            self.onError = onError
            do {
                let parameters = NWParameters.tcp
                parameters.requiredLocalEndpoint = .hostPort(host: .ipv4(.loopback),
                                                            port: NWEndpoint.Port(rawValue: Self.port)!)
                parameters.allowLocalEndpointReuse = true
                let listener = try NWListener(using: parameters)
                self.listener = listener
                listener.stateUpdateHandler = { [weak self, weak listener] state in
                    guard let self, let listener, self.listener === listener else { return }
                    switch state {
                    case .ready:
                        if self.peer == nil { self.status("맥북 USB 연결 대기") }
                    case .failed(let error):
                        self.fail("USB 연결을 준비하지 못했습니다. " + error.localizedDescription)
                    default: break
                    }
                }
                listener.newConnectionHandler = { [weak self, weak listener] connection in
                    guard let self, let listener, self.listener === listener,
                          self.peer == nil else {
                        connection.cancel()
                        return
                    }
                    self.accept(connection)
                }
                listener.start(queue: self.queue)
            } catch {
                self.fail("USB 전송을 시작할 수 없습니다. " + error.localizedDescription)
            }
        }
    }

    func send(_ packet: Data) {
        // Never queue camera buffers behind a slow USB connection.
        queue.sync {
            guard let peer, writable, !sending, !packet.isEmpty,
                  let size = UInt32(exactly: packet.count) else { return }
            sending = true
            var length = size.littleEndian
            var message = Data(capacity: 4 + packet.count)
            withUnsafeBytes(of: &length) { message.append(contentsOf: $0) }
            message.append(packet)
            peer.send(content: message, completion: .contentProcessed { [weak self, weak peer] error in
                guard let self, let peer, self.peer === peer else { return }
                self.sending = false
                if error != nil {
                    self.peerEnded()
                } else if !self.sentFirstFrame {
                    self.sentFirstFrame = true
                    self.status("LiDAR 데이터를 맥북으로 보내고 있습니다.")
                }
            })
        }
    }

    func stop() {
        queue.async { self.end() }
    }

    private func accept(_ connection: NWConnection) {
        peer = connection
        connection.stateUpdateHandler = { [weak self, weak connection] state in
            guard let self, let connection, self.peer === connection else { return }
            switch state {
            case .ready:
                self.writable = true
                self.status("맥북에 USB 연결됨")
                // No client payloads are used. A read also detects a closed peer
                // during a camera interruption or before the first frame.
                connection.receive(minimumIncompleteLength: 1, maximumLength: 1) { [weak self, weak connection] _, _, _, _ in
                    guard let self, let connection, self.peer === connection else { return }
                    self.peerEnded()
                }
            case .failed, .cancelled, .waiting:
                self.peerEnded()
            default: break
            }
        }
        connection.start(queue: queue)
    }

    private func status(_ message: String) {
        let report = onStatus
        DispatchQueue.main.async { report?(message) }
    }

    private func fail(_ message: String) {
        let report = onError
        end()
        DispatchQueue.main.async { report?(message) }
    }

    private func closePeer() {
        peer?.stateUpdateHandler = nil
        peer?.cancel()
        peer = nil
        sending = false
        writable = false
        sentFirstFrame = false
    }

    private func peerEnded() {
        closePeer()
        status("맥북 USB 연결 대기")
    }

    private func end() {
        listener?.stateUpdateHandler = nil
        listener?.newConnectionHandler = nil
        listener?.cancel()
        listener = nil
        closePeer()
        onStatus = nil
        onError = nil
    }
}

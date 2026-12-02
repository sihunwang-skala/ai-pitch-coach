import AVFoundation
import SwiftUI
import UIKit
import VisionKit

enum LinkMode: String, CaseIterable {
    case usb = "USB", wifi = "Wi-Fi"
}

@MainActor
final class CaptureModel: ObservableObject {
    @Published var address = ""
    @Published var mode: LinkMode = .usb {
        didSet { message = mode == .usb ? Self.usbHelp : Self.wifiHelp }
    }
    @Published private(set) var active = false
    @Published private(set) var sent = 0
    private static let usbHelp = "아이폰과 맥북을 USB 케이블로 연결하고, 신뢰 확인 창이 뜨면 ‘신뢰’를 누르세요."
    private static let wifiHelp = "같은 Wi-Fi에서 맥북 측정 화면의 QR을 스캔하거나 연결 주소를 붙여 넣으세요."
    @Published var message = CaptureModel.usbHelp

    private var generation = UUID()
    private var camera: LidarCamera?
    private var uploader: FrameUploader?
    private var usb: USBLidarSender?

    func start() {
        guard !active else { return }
        let current = UUID()
        let send: (Data) -> Void
        let handleError: (String) -> Void = { [weak self] text in
            Task { @MainActor in
                guard let self, self.generation == current else { return }
                self.stop(text)
            }
        }
        switch mode {
        case .usb:
            let sender = USBLidarSender()
            usb = sender
            sender.start(onStatus: { [weak self] text in
                Task { @MainActor in
                    guard let self, self.generation == current else { return }
                    self.message = text
                }
            }, onError: handleError)
            send = { sender.send($0) }
        case .wifi:
            guard let paired = PairingAddress(address) else {
                message = "맥북 측정 화면에서 연결 주소 전체를 복사하거나 QR을 다시 스캔하세요."
                return
            }
            let sender = FrameUploader(address: paired) { [weak self] event in
                Task { @MainActor in
                    guard let self, self.generation == current else { return }
                    switch event {
                    case .received:
                        self.sent += 1
                        self.message = "맥북에서 몸통 각도를 확인하세요."
                    case .retry(let text): self.message = text
                    case .stopped(let text): self.stop(text)
                    }
                }
            }
            uploader = sender
            send = { sender.offer($0) }
        }
        generation = current
        sent = 0
        active = true
        message = "후면 LiDAR를 준비하고 있어요. 카메라 접근을 허용하세요."
        UIApplication.shared.isIdleTimerDisabled = true
        let device = LidarCamera()
        camera = device
        device.start(onFrame: send, onError: handleError)
    }

    func stop(_ notice: String = "전송을 중지했어요.") {
        guard active else { return }
        generation = UUID()
        active = false
        uploader?.stop()
        uploader = nil
        usb?.stop()
        usb = nil
        camera?.stop()
        camera = nil
        UIApplication.shared.isIdleTimerDisabled = false
        message = notice
    }
}

@main
struct RehearsalLidarApp: App {
    var body: some Scene { WindowGroup { CaptureView() } }
}

struct CaptureView: View {
    @StateObject private var model = CaptureModel()
    @State private var scanning = false
    @FocusState private var editing: Bool
    @Environment(\.scenePhase) private var scenePhase

    var body: some View {
        ScrollView {
            HStack(alignment: .top, spacing: 28) {
                VStack(alignment: .leading, spacing: 12) {
                    Image(systemName: "viewfinder").font(.title).foregroundStyle(.teal)
                    Text("리허설 LiDAR").font(.largeTitle.bold())
                    Text("후면 카메라가 발표자를 향하게 고정하고, 이 화면의 글자가 똑바로 보이도록 아이폰을 가로로 두세요.")
                        .font(.callout).foregroundStyle(.secondary)
                }
                .frame(maxWidth: 260, alignment: .leading)

                VStack(alignment: .leading, spacing: 12) {
                    if model.active {
                        Label(model.mode == .wifi ? "맥북 수신 \(model.sent)프레임" : "USB · 후면 LiDAR",
                              systemImage: "arrow.up.right.circle")
                            .font(.headline).monospacedDigit()
                            .contentTransition(.identity)
                    } else {
                        Picker("맥북 연결 방식", selection: $model.mode) {
                            ForEach(LinkMode.allCases, id: \.self) { mode in Text(mode.rawValue).tag(mode) }
                        }
                        .pickerStyle(.segmented)
                    }
                    if !model.active && model.mode == .wifi {
                        Button {
                            editing = false
                            Task { await openScanner() }
                        } label: { Label("QR로 연결", systemImage: "qrcode.viewfinder") }
                        .buttonStyle(.bordered)
                        TextField("맥북 연결 주소", text: $model.address)
                            .font(.body.monospaced()).keyboardType(.URL)
                            .textInputAutocapitalization(.never).autocorrectionDisabled()
                            .textFieldStyle(.roundedBorder).privacySensitive().focused($editing)
                            .accessibilityLabel("맥북 연결 주소")
                            .submitLabel(.done).onSubmit { editing = false }
                    }
                    Text(model.message).font(.callout).foregroundStyle(.secondary)
                        .fixedSize(horizontal: false, vertical: true)
                    Button {
                        editing = false
                        if model.active { model.stop() } else { model.start() }
                    } label: {
                        Label(model.active ? "전송 중지" : "전송 시작",
                              systemImage: model.active ? "stop.fill" : "play.fill")
                            .frame(maxWidth: .infinity)
                    }
                    .buttonStyle(.borderedProminent).controlSize(.large)
                    .disabled(!model.active && model.mode == .wifi &&
                              model.address.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
            }
            .padding(24)
            .frame(maxWidth: 900)
            .frame(maxWidth: .infinity)
        }
        .tint(.teal)
        .sheet(isPresented: $scanning) {
            ZStack(alignment: .topTrailing) {
                PairingScanner { scanned in
                    scanning = false
                    switch scanned {
                    case .success(let url):
                        model.address = url
                        model.message = "맥북 연결 주소를 읽었어요. 아이폰을 고정한 뒤 전송을 시작하세요."
                    case .failure(let issue):
                        model.message = issue.localizedDescription
                    }
                }
                Button("닫기") { scanning = false }
                    .buttonStyle(.borderedProminent).padding()
            }
        }
        .onChange(of: scenePhase) { _, phase in
            if phase == .background {
                scanning = false
                model.stop("앱이 백그라운드로 이동해 전송을 중지했어요.")
            }
        }
    }

    @MainActor private func openScanner() async {
        let allowed = await AVCaptureDevice.requestAccess(for: .video)
        guard allowed else {
            model.message = "설정에서 카메라 권한을 허용하거나 맥북 주소를 직접 입력하세요."
            return
        }
        guard DataScannerViewController.isSupported, DataScannerViewController.isAvailable else {
            model.message = "현재 QR을 읽을 수 없어요. 맥북 주소를 직접 입력하세요."
            return
        }
        guard !model.active, scenePhase == .active else { return }
        scanning = true
    }
}

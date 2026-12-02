import SwiftUI
import VisionKit

enum ScanIssue: LocalizedError {
    case unavailable, wrongCode
    var errorDescription: String? {
        switch self {
        case .unavailable: return "QR 카메라를 열 수 없어요. 맥북 주소를 직접 입력하세요."
        case .wrongCode: return "측정 화면에 표시된 연결 QR을 스캔하세요."
        }
    }
}

struct PairingScanner: UIViewControllerRepresentable {
    var completion: (Result<String, ScanIssue>) -> Void

    func makeCoordinator() -> Coordinator { Coordinator(completion) }
    func makeUIViewController(context: Context) -> DataScannerViewController {
        let scanner = DataScannerViewController(
            recognizedDataTypes: [.barcode(symbologies: [.qr])], qualityLevel: .balanced,
            recognizesMultipleItems: false, isHighFrameRateTrackingEnabled: false,
            isHighlightingEnabled: true)
        scanner.delegate = context.coordinator
        DispatchQueue.main.async { [weak scanner] in
            guard let scanner, scanner.delegate != nil else { return }
            do { try scanner.startScanning() }
            catch { context.coordinator.finish(.failure(.unavailable), scanner) }
        }
        return scanner
    }
    func updateUIViewController(_ scanner: DataScannerViewController, context: Context) {}
    static func dismantleUIViewController(_ scanner: DataScannerViewController, coordinator: Coordinator) {
        scanner.delegate = nil
        scanner.stopScanning()
    }

    @MainActor final class Coordinator: NSObject, DataScannerViewControllerDelegate {
        private var completion: ((Result<String, ScanIssue>) -> Void)?
        init(_ completion: @escaping (Result<String, ScanIssue>) -> Void) {
            self.completion = completion
        }

        func finish(_ result: Result<String, ScanIssue>, _ scanner: DataScannerViewController) {
            guard let callback = completion else { return }
            completion = nil
            scanner.stopScanning()
            callback(result)
        }

        func dataScanner(_ scanner: DataScannerViewController, didAdd addedItems: [RecognizedItem],
                         allItems: [RecognizedItem]) {
            for case .barcode(let item) in addedItems {
                guard let value = item.payloadStringValue else { continue }
                finish(PairingAddress(value) == nil ? .failure(.wrongCode) : .success(value), scanner)
                return
            }
        }
        func dataScanner(_ scanner: DataScannerViewController,
                         becameUnavailableWithError error: DataScannerViewController.ScanningUnavailable) {
            finish(.failure(.unavailable), scanner)
        }
    }
}

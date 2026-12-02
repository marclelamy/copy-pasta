import XCTest
@testable import CopyPasta

final class SelectionTests: XCTestCase {
    func testCommandClickAddsAndRemovesOneCardButNeverTheLast() {
        let state = DrawerState()
        state.items = (0..<6).map {
            ClipItem(id: $0, createdAt: Date(), kind: .text, plainText: "\($0)", rtf: nil, html: nil,
                     imagePath: nil, thumb: nil, filePaths: [], sourceBundleID: nil, sourceAppName: nil,
                     contentHash: "\($0)", charCount: 1, pixelW: 0, pixelH: 0)
        }
        state.selectSingle(0)
        state.toggle(3)
        state.toggle(5)
        XCTAssertEqual(state.selectedIndices, [0, 3, 5])
        state.toggle(3)
        XCTAssertEqual(state.selectedIndices, [0, 5])
        state.toggle(0)
        state.toggle(5)   // the last one stays
        XCTAssertEqual(state.selectedIndices, [5])
    }
}

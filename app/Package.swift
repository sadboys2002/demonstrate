// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "Demonstrate",
    platforms: [.macOS(.v14)],
    targets: [
        .executableTarget(
            name: "Demonstrate",
            path: "Sources/Demonstrate",
            swiftSettings: [.swiftLanguageMode(.v5)]
        )
    ]
)

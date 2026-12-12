// swift-tools-version: 6.2
import PackageDescription
let package = Package(
    name: "studio-dia2",
    platforms: [.macOS(.v26)],
    products: [.executable(name: "studio-dia2", targets: ["StudioDia2"])],
    dependencies: [
        .package(name: "Dia2Runtime", path: "../../.cache/dia2-swift"),
        .package(url: "https://github.com/ml-explore/mlx-swift", from: "0.31.5"),
    ],
    targets: [.executableTarget(name: "StudioDia2", dependencies: [
        .product(name: "Dia2Core", package: "Dia2Runtime"),
        .product(name: "MLX", package: "mlx-swift"),
    ])]
)

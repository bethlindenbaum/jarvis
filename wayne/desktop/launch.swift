// Fixed system applications only. No documents, URLs, commands or user arguments.
import AppKit

func finish(_ status: String) -> Never {
    print(status)
    exit(0)
}

let allowed = [
    "Calculator": ("/System/Applications/Calculator.app", "com.apple.calculator"),
    "TextEdit": ("/System/Applications/TextEdit.app", "com.apple.TextEdit"),
    "Safari": ("/System/Cryptexes/App/System/Applications/Safari.app", "com.apple.Safari")
]
let args = CommandLine.arguments
guard args.count == 3, ["inspect", "launch"].contains(args[1]),
      let (path, identifier) = allowed[args[2]] else { finish("invalid") }
let target = URL(fileURLWithPath: path, isDirectory: true)
guard FileManager.default.fileExists(atPath: path) else { finish("missing") }
guard Bundle(url: target)?.bundleIdentifier == identifier else { finish("conflict") }

func matches(_ app: NSRunningApplication) -> Bool {
    guard let url = app.bundleURL else { return false }
    return app.bundleIdentifier == identifier && !app.isTerminated &&
        url.resolvingSymlinksInPath().path == target.resolvingSymlinksInPath().path
}

func status() -> String {
    let apps = NSRunningApplication.runningApplications(withBundleIdentifier: identifier)
    if apps.isEmpty { return "ready" }
    guard apps.allSatisfy(matches) else { return "conflict" }
    return apps.allSatisfy { $0.isFinishedLaunching } ? "running" : "starting"
}

let initial = status()
guard args[1] == "launch" && initial == "ready" else { finish(initial) }
let config = NSWorkspace.OpenConfiguration()
config.createsNewApplicationInstance = false
config.activates = true
NSWorkspace.shared.openApplication(at: target, configuration: config) { app, error in
    guard error == nil, let app = app, matches(app) else { finish("unverified") }
    finish("requested")
}
RunLoop.main.run()

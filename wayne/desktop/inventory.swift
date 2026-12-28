// Query only the current login session. Never activate an app or prompt for access.
import AppKit
import ApplicationServices

let workspace = NSWorkspace.shared
let running = workspace.runningApplications.filter { $0.activationPolicy == .regular }
    .compactMap { $0.localizedName }
let active = workspace.frontmostApplication?.localizedName
let screens: [[String: Any]] = NSScreen.screens.compactMap { screen in
    guard let number = screen.deviceDescription[NSDeviceDescriptionKey("NSScreenNumber")] as? NSNumber
        else { return nil }
    let id = number.uint32Value
    let bounds = CGDisplayBounds(id)
    let mode = CGDisplayCopyDisplayMode(id)
    return ["name": screen.localizedName, "builtin": CGDisplayIsBuiltin(id) != 0,
            "primary": CGDisplayIsMain(id) != 0,
            "x": Int(bounds.minX), "y": Int(bounds.minY),
            "width": Int(bounds.width), "height": Int(bounds.height),
            "pixels": mode.map { [$0.pixelWidth, $0.pixelHeight] } as Any]
}
// Explicit opt-in only. Copy a strict subset of metadata, never window names or pixels.
if CommandLine.arguments.dropFirst().elementsEqual(["--windows"]) {
    guard let records = CGWindowListCopyWindowInfo([.optionAll, .excludeDesktopElements],
        kCGNullWindowID) as? [[String: Any]] else { exit(2) }
    var windows = [[String: Any]]()
    for record in records {
        guard let layer = record[kCGWindowLayer as String] as? Int, layer == 0,
              let pid = record[kCGWindowOwnerPID as String] as? Int32,
              let app = NSRunningApplication(processIdentifier: pid),
              app.activationPolicy == .regular, let name = app.localizedName,
              let id = record[kCGWindowNumber as String] as? Int,
              let bounds = record[kCGWindowBounds as String] as? [String: Any],
              let rect = CGRect(dictionaryRepresentation: bounds as CFDictionary),
              rect.width >= 1, rect.height >= 1 else { continue }
        windows.append(["id": id, "pid": Int(pid), "app": name,
                        "x": Int(rect.minX), "y": Int(rect.minY),
                        "width": Int(rect.width), "height": Int(rect.height),
                        "hidden": app.isHidden, "frontApp": app.isActive,
                        "onscreen": record[kCGWindowIsOnscreen as String] as? Bool ?? false])
    }
    let payload: [String: Any] = ["screens": screens, "windows": windows]
    FileHandle.standardOutput.write(try JSONSerialization.data(withJSONObject: payload))
    exit(0)
}
let files = FileManager.default
let roots = [URL(fileURLWithPath: "/Applications"), URL(fileURLWithPath: "/System/Applications"),
             files.homeDirectoryForCurrentUser.appendingPathComponent("Applications")]
var installed = Set<String>()
var partial = false
func collect(_ url: URL) {
    // Count linked application bundles without enumerating their contents.
    var directory: ObjCBool = false
    if files.fileExists(atPath: url.path, isDirectory: &directory), directory.boolValue {
        installed.insert(url.deletingPathExtension().lastPathComponent)
    }
}
for root in roots where files.fileExists(atPath: root.path) {
    // Include top-level app entries hidden by Finder's directory enumerator.
    if let entries = try? files.contentsOfDirectory(at: root, includingPropertiesForKeys: nil) {
        for url in entries where url.pathExtension.lowercased() == "app" {
            collect(url)
        }
    } else {
        partial = true
    }
    guard let entries = files.enumerator(at: root, includingPropertiesForKeys: [.isDirectoryKey],
            options: [.skipsHiddenFiles, .skipsPackageDescendants],
            errorHandler: { _, _ in partial = true; return true }) else {
        partial = true
        continue
    }
    for case let url as URL in entries where url.pathExtension.lowercased() == "app" {
        entries.skipDescendants()
        collect(url)
    }
}
let inventory: [String: Any] = ["active": active as Any, "running": running,
    "screens": screens, "installed": Array(installed), "partial": partial,
    "accessibility": AXIsProcessTrusted()]
FileHandle.standardOutput.write(try JSONSerialization.data(withJSONObject: inventory))

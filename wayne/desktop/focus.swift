// Session-only object references. No window titles, keystrokes, launches or clicks.
import AppKit
import ApplicationServices

typealias Row = [String: Any]
let workspace = NSWorkspace.shared

func attribute(_ element: AXUIElement, _ key: String) -> CFTypeRef? {
    var result: CFTypeRef?
    guard AXUIElementCopyAttributeValue(element, key as CFString, &result) == .success
        else { return nil }
    return result
}

func focused(_ root: AXUIElement) -> AXUIElement? {
    guard let value = attribute(root, kAXFocusedWindowAttribute),
          CFGetTypeID(value) == AXUIElementGetTypeID() else { return nil }
    return (value as! AXUIElement)
}

func windows(_ root: AXUIElement) -> [AXUIElement]? {
    return attribute(root, kAXWindowsAttribute) as? [AXUIElement]
}

func geometry(_ item: AXUIElement) -> String {
    var point = CGPoint.zero
    var size = CGSize.zero
    guard let p = attribute(item, kAXPositionAttribute), CFGetTypeID(p) == AXValueGetTypeID(),
          let s = attribute(item, kAXSizeAttribute), CFGetTypeID(s) == AXValueGetTypeID(),
          AXValueGetValue(p as! AXValue, .cgPoint, &point),
          AXValueGetValue(s as! AXValue, .cgSize, &size) else { return "unknown position" }
    return "\(Int(size.width)) × \(Int(size.height)) at (\(Int(point.x)), \(Int(point.y)))"
}

struct Target {
    let app: NSRunningApplication
    let window: AXUIElement?
    var root: AXUIElement { AXUIElementCreateApplication(app.processIdentifier) }
    var name: String { app.localizedName ?? "Unknown" }
    var valid: Bool {
        guard !app.isTerminated, app.activationPolicy == .regular,
              let current = NSRunningApplication(processIdentifier: app.processIdentifier),
              current == app else { return false }
        guard let w = window else { return true }
        return AXIsProcessTrusted() && windows(root)?.contains(where: { CFEqual($0, w) }) == true
    }
    var minimized: Bool? {
        guard let w = window else { return false }
        return attribute(w, kAXMinimizedAttribute) as? Bool
    }
    var selected: Bool {
        guard workspace.frontmostApplication == app else { return false }
        guard let w = window else { return true }
        guard let f = focused(root) else { return false }
        return minimized == false && CFEqual(w, f)
    }
    func describe() -> Row {
        return ["name": name, "specific": window != nil, "geometry": window.map(geometry) ?? "",
                "minimized": minimized as Any]
    }
}

func currentTarget() -> Target? {
    guard let app = workspace.frontmostApplication, app.activationPolicy == .regular else { return nil }
    let root = AXUIElementCreateApplication(app.processIdentifier)
    return Target(app: app, window: AXIsProcessTrusted() ? focused(root) : nil)
}

var choices = [Int: Target]()
var serial = 0
var previous: Target?
var pending: (Target, Bool, TimeInterval)?
func handle(_ input: Row) -> Row {
    let plan = pending
    pending = nil
    let command = input["command"] as? String ?? ""
    if command == "cancel" { return ["status":"cancelled"] }
    if command == "apply" {
        guard let (target, restore, deadline) = plan,
              ProcessInfo.processInfo.systemUptime < deadline, target.valid,
              target.minimized == restore else { return ["status":"changed"] }
        if target.selected { return ["status":"already"] }
        let old = currentTarget()
        if let w = target.window, restore {
            guard AXUIElementSetAttributeValue(w, kAXMinimizedAttribute as CFString,
                                              kCFBooleanFalse) == .success
                else { return ["status":"unverified"] }
        }
        if workspace.frontmostApplication != target.app {
            _ = target.app.activate(options: [])
        }
        if let w = target.window {
            _ = AXUIElementSetAttributeValue(w, kAXMainAttribute as CFString, kCFBooleanTrue)
            _ = AXUIElementSetAttributeValue(target.root, kAXFocusedWindowAttribute as CFString, w)
            _ = AXUIElementPerformAction(w, kAXRaiseAction as CFString)
        }
        for _ in 0..<30 {
            RunLoop.current.run(until: Date(timeIntervalSinceNow: 0.08))
            if target.selected {
                previous = old
                return ["status":"verified"]
            }
        }
        return ["status":"unverified"]
    }

    let target: Target
    switch command {
    case "back":
        guard let last = previous else { return ["status":"noPrevious"] }
        target = last
    case "select":
        guard let id = input["id"] as? Int, let chosen = choices[id]
            else { return ["status":"changed"] }
        target = chosen
    case "list", "app":
        if command == "list" { choices.removeAll() }
        guard let name = input["name"] as? String else { return ["status":"invalid"] }
        let matches = workspace.runningApplications.filter {
            $0.activationPolicy == .regular && $0.localizedName?.caseInsensitiveCompare(name) == .orderedSame
        }
        guard matches.count == 1 else { return ["status": matches.isEmpty ? "missing" : "ambiguous"] }
        let app = matches[0]
        if command == "list" {
            guard AXIsProcessTrusted() else { return ["status":"access"] }
            let root = AXUIElementCreateApplication(app.processIdentifier)
            guard let items = windows(root) else { return ["status":"unavailable"] }
            var rows = [Row]()
            for w in items where (attribute(w, kAXSubroleAttribute) as? String) == kAXStandardWindowSubrole {
                serial += 1
                let entry = Target(app: app, window: w)
                choices[serial] = entry
                var row = entry.describe()
                row["id"] = serial
                row["focused"] = entry.selected
                rows.append(row)
            }
            return ["status":"listed", "windows":rows]
        }
        target = Target(app: app, window: nil)
    default: return ["status":"invalid"]
    }
    guard target.valid else { return ["status":"changed"] }
    guard let restore = target.minimized else { return ["status":"unavailable"] }
    if target.selected { return ["status":"already"] }
    pending = (target, restore, ProcessInfo.processInfo.systemUptime + 60)
    var result = target.describe()
    result["status"] = "preview"
    return result
}

while let line = readLine() {
    RunLoop.current.run(until: Date(timeIntervalSinceNow: 0.03))
    guard let request = try? JSONSerialization.jsonObject(with: Data(line.utf8)) as? Row
        else { break }
    let result = handle(request)
    FileHandle.standardOutput.write(try JSONSerialization.data(withJSONObject: result) + Data([10]))
}

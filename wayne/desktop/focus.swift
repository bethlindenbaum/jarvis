// Session-only references. No window titles, global keystrokes or arbitrary menu actions.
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

// Only these reviewed app/menu combinations may create windows.
let supported = [
    "Safari": ("com.apple.Safari", "/System/Cryptexes/App/System/Applications/Safari.app", "New Window"),
    "TextEdit": ("com.apple.TextEdit", "/System/Applications/TextEdit.app", "New"),
    "Calculator": ("com.apple.calculator", "/System/Applications/Calculator.app", "")
]

func verifiedApp(_ name: String) -> NSRunningApplication? {
    guard let (bundle, path, _) = supported[name] else { return nil }
    let matches = NSRunningApplication.runningApplications(withBundleIdentifier: bundle)
    guard matches.count == 1, let app = matches.first, app.isFinishedLaunching,
          !app.isTerminated, app.activationPolicy == .regular,
          app.bundleURL?.resolvingSymlinksInPath().path ==
          URL(fileURLWithPath: path).resolvingSymlinksInPath().path else { return nil }
    return app
}

func standard(_ root: AXUIElement) -> [AXUIElement]? {
    guard let all = windows(root) else { return nil }
    var result = [AXUIElement]()
    for item in all {
        guard let role = attribute(item, kAXSubroleAttribute) as? String else { return nil }
        if role == kAXStandardWindowSubrole { result.append(item) }
        if role == kAXDialogSubrole || role == kAXSystemDialogSubrole { return nil }
    }
    return result
}

func children(_ item: AXUIElement) -> [AXUIElement] {
    attribute(item, kAXChildrenAttribute) as? [AXUIElement] ?? []
}

func newMenu(_ root: AXUIElement, _ title: String) -> AXUIElement? {
    guard !title.isEmpty, let bar = attribute(root, kAXMenuBarAttribute),
          CFGetTypeID(bar) == AXUIElementGetTypeID() else { return nil }
    for header in children(bar as! AXUIElement)
        where attribute(header, kAXTitleAttribute) as? String == "File" {
        for menu in children(header) {
            for item in children(menu) where
                attribute(item, kAXMenuItemCmdCharAttribute) as? String == "N" &&
                attribute(item, kAXMenuItemCmdModifiersAttribute) as? Int == 0 &&
                attribute(item, kAXTitleAttribute) as? String == title &&
                attribute(item, kAXEnabledAttribute) as? Bool == true {
                return item
            }
        }
    }
    return nil
}

struct Creation {
    let name: String
    let app: NSRunningApplication
    let originals: [AXUIElement]
    let deadline = ProcessInfo.processInfo.systemUptime + 60

    func preserved(_ current: [AXUIElement]) -> Bool {
        originals.allSatisfy { old in current.contains { CFEqual(old, $0) } }
    }

    func perform() -> Row {
        guard ProcessInfo.processInfo.systemUptime < deadline, AXIsProcessTrusted(),
              verifiedApp(name) == app, let (_, _, title) = supported[name] else {
            return ["status":"changed"]
        }
        let root = AXUIElementCreateApplication(app.processIdentifier)
        guard let current = standard(root), current.count == originals.count,
              preserved(current) else { return ["status":"changed"] }
        let old = currentTarget()
        if workspace.frontmostApplication != app {
            _ = app.activate(options: [])
            for _ in 0..<20 {
                RunLoop.current.run(until: Date(timeIntervalSinceNow: 0.06))
                if workspace.frontmostApplication == app { break }
            }
        }
        guard workspace.frontmostApplication == app, let latest = standard(root),
              latest.count == originals.count, preserved(latest), let menu = newMenu(root, title)
            else { return ["status":"changed"] }
        guard AXUIElementPerformAction(menu, kAXPressAction as CFString) == .success else {
            return ["status":"unverified"]
        }
        for _ in 0..<40 {
            RunLoop.current.run(until: Date(timeIntervalSinceNow: 0.1))
            guard !app.isTerminated else { break }
            if let now = standard(root), now.count == originals.count + 1, preserved(now),
               let added = now.first(where: { item in !originals.contains { CFEqual($0, item) } }),
               Target(app: app, window: added).selected {
                previous = old
                return ["status":"created", "count":now.count]
            }
        }
        return ["status":"unverified"]
    }
}

var creation: Creation?

var choices = [Int: Target]()
var serial = 0
var previous: Target?
var pending: (Target, Bool, TimeInterval)?
func handle(_ input: Row) -> Row {
    let newWindow = creation
    creation = nil
    let plan = pending
    pending = nil
    let command = input["command"] as? String ?? ""
    if command == "cancel" { return ["status":"cancelled"] }
    if command == "create" {
        return newWindow?.perform() ?? ["status":"changed"]
    }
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
    case "openExisting":
        guard let name = input["name"] as? String, let app = verifiedApp(name),
              let (_, _, title) = supported[name] else { return ["status":"changed"] }
        let root = AXUIElementCreateApplication(app.processIdentifier)
        if title.isEmpty {
            if AXIsProcessTrusted() {
                guard let items = standard(root), items.count == 1 else { return ["status":"unavailable"] }
                target = Target(app: app, window: items[0])
            } else {
                target = Target(app: app, window: nil)
            }
        } else {
            guard AXIsProcessTrusted() else { return ["status":"access"] }
            guard let items = standard(root), newMenu(root, title) != nil else {
                return ["status":"unavailable"]
            }
            creation = Creation(name: name, app: app, originals: items)
            return ["status":"offer", "count":items.count]
        }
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
